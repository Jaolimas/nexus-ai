"""Casos de uso das missões: criar, decidir o plano, acompanhar, retomar e cancelar."""

import logging
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.types import Command
from langsmith import tracing_context
from psycopg.rows import DictRow, dict_row
from sqlalchemy import exists, func, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, joinedload, selectinload, sessionmaker

from backend.agents.models import AgentRun, LlmUsage
from backend.agents.service import AgentService
from backend.approvals.models import OPEN, ApprovalRequest
from backend.approvals.service import ApprovalService
from backend.audit.service import record_audit
from backend.core.config import Settings
from backend.core.context import correlation_id
from backend.core.errors import AppError, Conflict, NotFound
from backend.identity.models import Organization, User
from backend.identity.rbac import AGENTS_RUN
from backend.knowledge.service import KnowledgeService
from backend.missions.models import (
    FINISHED,
    WORKING,
    Mission,
    MissionEvent,
    MissionStatus,
    MissionTask,
)
from backend.missions.roles import PLANNER, VALIDATOR
from backend.missions.workflow import (
    MAX_PLAN_VERSIONS,
    AgentFailed,
    ExecutionStopped,
    MissionHalted,
    MissionWorkflow,
)
from backend.organization import service as organization
from backend.workflows.registry import WorkflowTemplate, load_workflows

logger = logging.getLogger(__name__)

_HEARTBEAT_SECONDS = 10
_STALE = timedelta(seconds=60)
_SETUP_LOCK = 0x4E455855
_NOT_STARTED = "O processo que executa as missões não respondeu. Retome quando ele voltar."
_STOPPED = "A NEXUS foi encerrada durante a missão. Você pode retomar do ponto em que parou."

PlanAction = Literal["approve", "change", "reject"]


@dataclass(frozen=True)
class Readiness:
    problem: str | None
    default_budget_usd: Decimal


class MissionService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        agents: AgentService,
        approvals: ApprovalService,
        knowledge: KnowledgeService,
        *,
        executes: bool = True,
    ) -> None:
        self._sessions = session_factory
        self._settings = settings
        self._agents = agents
        self._approvals = approvals
        self._knowledge = knowledge
        self._executes = executes
        self._active: dict[UUID, UUID] = {}
        self._lock = threading.Lock()
        self._checkpoints_ready = False

    def readiness(
        self, db: Session, organization_id: UUID, workflow: WorkflowTemplate | None = None
    ) -> Readiness:
        problem = None
        team = workflow.team if workflow else (PLANNER, VALIDATOR)
        try:
            members = [organization.get_agent(db, organization_id, code) for code in team]
            for agent in members:
                self._agents.runtime_for(agent)
            if missing := [agent.name for agent in members if agent.status != "active"]:
                reason = (
                    "Este workflow precisa de toda a equipe dele em atividade."
                    if workflow
                    else "Uma missão precisa do CEO, que planeja, e do COO, que valida."
                )
                raise Conflict(f"{reason} Falta ativar: {', '.join(missing)}.")
        except AppError as error:
            problem = error.message
        return Readiness(
            problem, min(self._settings.ai_mission_budget_usd, self._settings.ai_budget_24h_usd)
        )

    def create(
        self,
        db: Session,
        user: User,
        objective: str,
        budget_usd: Decimal | None,
        *,
        workflow: WorkflowTemplate | None = None,
        title: str | None = None,
    ) -> UUID:
        ready = self.readiness(db, user.organization_id, workflow)
        if ready.problem:
            raise Conflict(ready.problem)
        self._require_free_slot(db, user.organization_id)
        mission = Mission(
            id=uuid4(),
            organization_id=user.organization_id,
            created_by=user.id,
            title=title or objective.splitlines()[0][:120],
            objective=objective,
            workflow_code=workflow.code if workflow else None,
            workflow_version=workflow.version if workflow else None,
            budget_usd=budget_usd or ready.default_budget_usd,
            correlation_id=correlation_id.get(),
        )
        db.add(mission)
        db.flush()
        self._note(
            db,
            mission,
            user,
            "created",
            f"Missão criada pelo workflow {workflow.name}."
            if workflow
            else "Missão criada. O CEO está planejando.",
            {"workflow": workflow.code, "version": workflow.version} if workflow else None,
        )
        self._launch(db, mission, "planning", None)
        return mission.id

    def decide(
        self,
        db: Session,
        user: User,
        mission_id: UUID,
        action: PlanAction,
        plan_version: int,
        comment: str,
    ) -> None:
        self._require_free_slot(db, user.organization_id)
        mission = self._locked(db, user.organization_id, mission_id)
        if mission.status != "awaiting_approval":
            raise Conflict("Esta missão não está esperando a sua decisão.")
        if mission.plan_version != plan_version:
            raise Conflict("O plano mudou desde que você o abriu. Leia a versão atual.")
        if action == "change" and mission.plan_version >= MAX_PLAN_VERSIONS:
            raise Conflict("Esta missão já teve planos demais. Aprove, recuse ou crie outra.")
        details = {"plan_version": plan_version, "comment": comment[:500]}
        text = {
            "approve": "Você aprovou o plano. A equipe começou.",
            "change": "Você pediu mudanças no plano.",
            "reject": "Você recusou o plano.",
        }[action]
        self._note(db, mission, user, f"plan_{action}", text, details)
        if action == "reject":
            self._finish(db, mission, "cancelled", "O plano foi recusado.")
            db.commit()
            self._forget(mission.id)
            return
        resume = Command[Any](resume={"action": action, "comment": comment})
        self._launch(db, mission, "planning" if action == "change" else "running", resume)

    def resume(self, db: Session, user: User, mission_id: UUID, budget_usd: Decimal | None) -> None:
        self._require_free_slot(db, user.organization_id)
        mission = self._locked(db, user.organization_id, mission_id)
        if mission.status != "interrupted":
            raise Conflict("Só uma missão interrompida pode ser retomada.")
        workflow = load_workflows().get(mission.workflow_code or "")
        ready = self.readiness(db, user.organization_id, workflow)
        if ready.problem:
            raise Conflict(ready.problem)
        if budget_usd:
            mission.budget_usd = budget_usd
        self._note(
            db, mission, user, "resumed", "Missão retomada.", {"budget": str(mission.budget_usd)}
        )
        self._launch(db, mission, "planning" if mission.plan_version == 0 else "running", None)

    def cancel(self, db: Session, user: User, mission_id: UUID) -> None:
        self.mark_stale(db, user.organization_id)
        mission = self._locked(db, user.organization_id, mission_id)
        if mission.status in FINISHED:
            raise Conflict("Esta missão já terminou.")
        if mission.cancel_requested_at:
            return
        mission.cancel_requested_at = datetime.now(UTC)
        self._note(db, mission, user, "cancel_requested", "Você cancelou a missão.")
        if mission.status not in WORKING:
            # Ninguém está executando: o encerramento é feito aqui mesmo.
            self._finish(db, mission, "cancelled", None)
        db.commit()
        if mission.status in FINISHED:
            self._forget(mission.id)

    def continue_waiting(self, db: Session) -> None:
        """Segue as missões cujas ações já foram todas decididas, vencidas ou executadas."""
        ready = db.execute(
            select(Mission.id, Mission.organization_id)
            .where(
                Mission.status == "awaiting_actions",
                ~exists().where(
                    ApprovalRequest.mission_id == Mission.id, ApprovalRequest.status.in_(OPEN)
                ),
            )
            .order_by(Mission.created_at)
        ).all()
        for mission_id, organization_id in ready:
            try:
                self._require_free_slot(db, organization_id)
            except Conflict:
                # Outra missão está em andamento; esta segue quando ela terminar.
                db.rollback()
                continue
            mission = self._locked(db, organization_id, mission_id)
            if mission.status == "awaiting_actions":
                self._event(db, mission, "continued", "Ações decididas. A missão continua.")
                self._launch(db, mission, "running", Command[Any](resume=True))
            db.rollback()

    def get(self, db: Session, organization_id: UUID, mission_id: UUID) -> Mission:
        self.mark_stale(db, organization_id)
        mission = db.scalar(
            select(Mission).where(
                Mission.id == mission_id, Mission.organization_id == organization_id
            )
        )
        if mission is None:
            raise NotFound("Esta missão não existe.")
        return mission

    def list_missions(
        self, db: Session, organization_id: UUID, limit: int, workflow: str | None = None
    ) -> Sequence[Mission]:
        self.mark_stale(db, organization_id)
        return db.scalars(
            select(Mission)
            .where(
                Mission.organization_id == organization_id,
                *((Mission.workflow_code == workflow,) if workflow else ()),
            )
            .order_by(Mission.created_at.desc(), Mission.id)
            .limit(limit)
        ).all()

    def tasks(self, db: Session, mission: Mission) -> Sequence[MissionTask]:
        return db.scalars(
            select(MissionTask)
            .where(
                MissionTask.mission_id == mission.id,
                MissionTask.plan_version == mission.plan_version,
            )
            .order_by(MissionTask.position)
            .options(joinedload(MissionTask.agent), selectinload(MissionTask.depends_on))
        ).all()

    def runs(self, db: Session, mission: Mission) -> Sequence[AgentRun]:
        return db.scalars(
            select(AgentRun)
            .where(AgentRun.mission_id == mission.id)
            .order_by(AgentRun.created_at)
            .options(joinedload(AgentRun.agent))
        ).all()

    def used_confidential(self, db: Session, mission_id: UUID) -> bool:
        return bool(
            db.scalar(
                select(exists().where(AgentRun.mission_id == mission_id, AgentRun.confidential))
            )
        )

    def events(self, db: Session, mission_id: UUID, after: int = 0) -> Sequence[MissionEvent]:
        return db.scalars(
            select(MissionEvent)
            .where(MissionEvent.mission_id == mission_id, MissionEvent.id > after)
            .order_by(MissionEvent.id)
        ).all()

    def costs(self, db: Session, mission_ids: Sequence[UUID]) -> dict[UUID, Decimal]:
        rows = db.execute(
            select(AgentRun.mission_id, func.sum(LlmUsage.estimated_cost))
            .join(LlmUsage, LlmUsage.run_id == AgentRun.id)
            .where(AgentRun.mission_id.in_(mission_ids))
            .group_by(AgentRun.mission_id)
        )
        return {mission_id: cost for mission_id, cost in rows if mission_id}

    def mark_stale(self, db: Session, organization_id: UUID) -> None:
        """Torna retomáveis as missões cujo processo morreu sem avisar."""
        stale = db.scalars(
            select(Mission)
            .where(
                Mission.organization_id == organization_id,
                Mission.status.in_(WORKING),
                Mission.heartbeat_at < datetime.now(UTC) - _STALE,
            )
            .with_for_update(skip_locked=True)
        ).all()
        for mission in stale:
            if mission.cancel_requested_at:
                self._finish(db, mission, "cancelled", None)
            else:
                self._interrupt(db, mission, _NOT_STARTED if mission.queued_at else _STOPPED)
        db.commit()

    def shutdown(self) -> None:
        with self._lock:
            active = dict(self._active)
        for mission_id, execution_id in active.items():
            with self._sessions() as db:
                mission = db.get_one(Mission, mission_id, with_for_update=True)
                if mission.execution_id == execution_id and mission.status in WORKING:
                    self._interrupt(db, mission, _STOPPED)
                db.commit()

    # Execução

    def _launch(
        self,
        db: Session,
        mission: Mission,
        status: MissionStatus,
        resume: Command[Any] | None,
    ) -> None:
        execution_id = uuid4()
        mission.status = status
        mission.message = None
        mission.execution_id = execution_id
        mission.heartbeat_at = datetime.now(UTC)
        if not self._executes:
            mission.queued_at = datetime.now(UTC)
            mission.queued_resume = {"value": resume.resume} if resume else None
            db.commit()
            return
        db.commit()
        self._spawn(mission.id, execution_id, resume)

    def run_queued(self, db: Session) -> int:
        """Começa o que a API deixou na fila. Outro worker não pega a mesma missão."""
        missions = db.scalars(
            select(Mission)
            .where(Mission.queued_at.is_not(None), Mission.status.in_(WORKING))
            .order_by(Mission.queued_at)
            .with_for_update(skip_locked=True)
        ).all()
        work = []
        for mission in missions:
            resume = mission.queued_resume
            command = Command[Any](resume=resume["value"]) if resume else None
            mission.queued_at = mission.queued_resume = None
            mission.heartbeat_at = datetime.now(UTC)
            if mission.execution_id:
                work.append((mission.id, mission.execution_id, command))
        db.commit()
        for item in work:
            self._spawn(*item)
        return len(work)

    def _spawn(self, mission_id: UUID, execution_id: UUID, resume: Command[Any] | None) -> None:
        with self._lock:
            self._active[mission_id] = execution_id
        threading.Thread(
            target=self._work,
            args=(mission_id, execution_id, resume),
            daemon=True,
            name="mission",
        ).start()

    def _work(self, mission_id: UUID, execution_id: UUID, resume: Command[Any] | None) -> None:
        status: MissionStatus
        message: str | None
        done = threading.Event()
        beat = threading.Thread(
            target=self._heartbeat, args=(mission_id, execution_id, done), daemon=True
        )
        beat.start()
        try:
            status, message = self._run_graph(mission_id, execution_id, resume)
        except ExecutionStopped:
            status, message = "cancelled", None
        except (AgentFailed, MissionHalted) as halt:
            status, message = "interrupted", str(halt)[:500]
        except AppError as error:
            status, message = "interrupted", error.message
        except Exception:
            logger.exception("mission_crashed", extra={"mission_id": str(mission_id)})
            status = "interrupted"
            message = "A missão parou por um erro interno. O detalhe está no log da API."
        finally:
            done.set()
        try:
            self._close(mission_id, execution_id, status, message)
        except Exception:
            # Sem sinal de vida, a missão vira "interrompida" na próxima leitura.
            logger.exception("mission_not_recorded", extra={"mission_id": str(mission_id)})
        finally:
            with self._lock:
                if self._active.get(mission_id) == execution_id:
                    del self._active[mission_id]
        # Uma decisão pode ter chegado antes de a pausa ser gravada, ou outra missão esperava a vez.
        try:
            with self._sessions() as db:
                self.continue_waiting(db)
        except Exception:
            logger.warning("mission_continuation_failed", exc_info=True)

    def _run_graph(
        self, mission_id: UUID, execution_id: UUID, resume: Command[Any] | None
    ) -> tuple[MissionStatus, str | None]:
        with self._sessions() as db:
            mission = db.get_one(Mission, mission_id)
            correlation_id.set(mission.correlation_id)
            user = db.get_one(User, mission.created_by)
            permissions = frozenset(user.permission_codes) if user.is_active else frozenset()
            if AGENTS_RUN not in permissions:
                raise MissionHalted("Quem criou a missão não pode mais dar tarefas aos agentes.")
            planner = organization.get_agent(db, mission.organization_id, PLANNER)
            runtime = self._agents.runtime_for(planner)
            spent = self.costs(db, [mission_id]).get(mission_id, Decimal(0))
            # Execuções que ficaram abertas em um processo que já morreu.
            db.execute(
                update(AgentRun)
                .where(AgentRun.mission_id == mission_id, AgentRun.status == "running")
                .values(
                    status="failed",
                    error_code="interrupted",
                    error_message="A execução foi interrompida e será refeita.",
                    finished_at=datetime.now(UTC),
                )
            )
            db.commit()
        workflow = MissionWorkflow(
            sessions=self._sessions,
            runtime=runtime,
            approvals=self._approvals,
            knowledge=self._knowledge,
            registry=self._agents.registry,
            mission=mission,
            execution_id=execution_id,
            permissions=permissions,
            spent=spent,
        )
        # O LangGraph não envia dados a serviços externos, mesmo que o ambiente peça.
        with self._checkpointer() as saver, tracing_context(enabled=False):
            graph = workflow.compile(saver)
            config: Any = {
                "configurable": {"thread_id": str(mission_id)},
                "max_concurrency": self._settings.ai_max_concurrent_runs,
                "recursion_limit": 100,
            }
            started = saver.get_tuple(config) is not None
            entry: Any = resume if resume else None if started else {"plan_version": 0}
            result = graph.invoke(entry, config, durability="sync")
            if waiting := graph.get_state(config).next:
                at_actions = waiting[0] == "actions"
                return "awaiting_actions" if at_actions else "awaiting_approval", None
        return result["outcome"], result.get("message") or None

    @contextmanager
    def _checkpointer(self) -> Iterator[PostgresSaver]:
        url = make_url(self._settings.database_url.get_secret_value()).set(drivername="postgresql")
        with psycopg.Connection[DictRow].connect(
            url.render_as_string(hide_password=False),
            autocommit=True,
            prepare_threshold=0,
            row_factory=dict_row,
            connect_timeout=3,
            options="-csearch_path=langgraph",
        ) as connection:
            # Só tipos simples voltam do banco; nada de reconstruir objetos arbitrários.
            serde = JsonPlusSerializer(allowed_msgpack_modules=None)
            saver = PostgresSaver(connection, serde=serde)
            if not self._checkpoints_ready:
                connection.execute("SELECT pg_advisory_lock(%s)", (_SETUP_LOCK,))
                try:
                    # Em produção a conta da aplicação não cria tabelas: grant-app-role já criou.
                    if self._may_create(connection):
                        saver.setup()
                finally:
                    connection.execute("SELECT pg_advisory_unlock(%s)", (_SETUP_LOCK,))
                self._checkpoints_ready = True
            yield saver

    def _may_create(self, connection: psycopg.Connection[DictRow]) -> bool:
        row = connection.execute(
            "SELECT has_schema_privilege('langgraph', 'CREATE') AS allowed"
        ).fetchone()
        return bool(row and row["allowed"])

    def _heartbeat(self, mission_id: UUID, execution_id: UUID, done: threading.Event) -> None:
        while not done.wait(_HEARTBEAT_SECONDS):
            try:
                with self._sessions() as db:
                    db.execute(
                        update(Mission)
                        .where(Mission.id == mission_id, Mission.execution_id == execution_id)
                        .values(heartbeat_at=datetime.now(UTC))
                    )
                    db.commit()
            except Exception:
                logger.warning("mission_heartbeat_failed", exc_info=True)

    def _close(
        self, mission_id: UUID, execution_id: UUID, status: MissionStatus, message: str | None
    ) -> None:
        with self._sessions() as db:
            mission = db.get_one(Mission, mission_id, with_for_update=True)
            if mission.execution_id != execution_id or mission.status not in WORKING:
                return
            if mission.cancel_requested_at and status not in FINISHED:
                status, message = "cancelled", None
            if status == "awaiting_approval":
                mission.status = status
                mission.execution_id = None
                self._event(db, mission, "awaiting_approval", "O plano espera a sua decisão.")
            elif status == "awaiting_actions":
                mission.status = status
                mission.execution_id = None
                self._event(db, mission, status, "As ações propostas esperam a sua decisão.")
            elif status == "interrupted":
                self._interrupt(db, mission, message or _STOPPED)
            else:
                self._finish(db, mission, status, message)
            db.commit()
        if status in FINISHED:
            self._forget(mission_id)

    def _forget(self, mission_id: UUID) -> None:
        """Apaga os checkpoints: depois do fim, o histórico está nas tabelas da NEXUS."""
        try:
            with self._checkpointer() as saver:
                saver.delete_thread(str(mission_id))
        except Exception:
            logger.warning("mission_checkpoints_kept", exc_info=True)

    # Registro

    def _interrupt(self, db: Session, mission: Mission, message: str) -> None:
        mission.status = "interrupted"
        mission.message = message
        mission.execution_id = None
        mission.queued_at = mission.queued_resume = None
        self._event(db, mission, "interrupted", "A missão parou e pode ser retomada.")
        self._audit(db, mission, None, "interrupted", {"reason": message})

    def _finish(
        self, db: Session, mission: Mission, status: MissionStatus, message: str | None
    ) -> None:
        mission.status = status
        mission.message = message
        mission.execution_id = None
        mission.queued_at = mission.queued_resume = None
        mission.finished_at = datetime.now(UTC)
        self._approvals.cancel_for_mission(db, mission.id)
        db.execute(
            update(MissionTask)
            .where(
                MissionTask.mission_id == mission.id,
                MissionTask.plan_version == mission.plan_version,
                MissionTask.status.in_(("pending", "running", "in_review")),
            )
            .values(status="cancelled")
        )
        text = {
            "completed": "Missão concluída.",
            "partial": "Missão concluída em parte.",
            "failed": "A missão falhou.",
            "cancelled": "Missão cancelada.",
        }[status]
        self._event(db, mission, status, text)
        self._audit(db, mission, None, "finished", {"status": status})

    def _note(
        self,
        db: Session,
        mission: Mission,
        user: User,
        kind: str,
        text: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._event(db, mission, kind, text)
        self._audit(db, mission, user, kind, details or {})

    def _event(self, db: Session, mission: Mission, kind: str, text: str) -> None:
        db.add(MissionEvent(mission_id=mission.id, kind=kind, message=text))

    def _audit(
        self, db: Session, mission: Mission, user: User | None, kind: str, details: dict[str, Any]
    ) -> None:
        record_audit(
            db,
            organization_id=mission.organization_id,
            actor_type="user" if user else "system",
            actor_id=user.id if user else None,
            event_type=f"mission.{kind}",
            entity_type="mission",
            entity_id=mission.id,
            details=details,
        )

    def _locked(self, db: Session, organization_id: UUID, mission_id: UUID) -> Mission:
        mission = db.scalar(
            select(Mission)
            .where(Mission.id == mission_id, Mission.organization_id == organization_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if mission is None:
            raise NotFound("Esta missão não existe.")
        return mission

    def _require_free_slot(self, db: Session, organization_id: UUID) -> None:
        """Uma missão em andamento por vez; as que esperam decisão não contam."""
        self.mark_stale(db, organization_id)
        db.execute(
            select(Organization.id).where(Organization.id == organization_id).with_for_update()
        )
        if db.scalar(
            select(Mission.id)
            .where(Mission.organization_id == organization_id, Mission.status.in_(WORKING))
            .limit(1)
        ):
            raise Conflict("Já há uma missão em andamento. Aguarde ou cancele antes.")
