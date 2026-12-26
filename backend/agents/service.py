"""Casos de uso dos agentes: ativar, pausar, dar uma tarefa, acompanhar e cancelar."""

import contextvars
import logging
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload, selectinload, sessionmaker

from backend.agents.definition import AgentDefinition, load_registry
from backend.agents.models import AgentRun, LlmUsage
from backend.agents.runtime import AgentRuntime, Job
from backend.agents.usage import spent_last_24h
from backend.ai.factory import build_provider
from backend.ai.ports import ModelProvider
from backend.ai.pricing import PRICES
from backend.approvals.service import ApprovalService
from backend.audit.service import record_audit
from backend.core.config import Settings
from backend.core.context import correlation_id
from backend.core.errors import AppError, Conflict, NotFound, ServiceUnavailable, TooManyAttempts
from backend.identity.models import Organization, User
from backend.identity.rbac import AGENTS_RUN
from backend.integrations.gateway import DataGateway
from backend.knowledge.service import KnowledgeService
from backend.organization import service as organization
from backend.organization.models import Agent

logger = logging.getLogger(__name__)

# Tempo para uma última chamada ao modelo terminar depois do prazo.
_GRACE = timedelta(seconds=30)


@dataclass(frozen=True)
class AiStatus:
    provider: str
    model: str
    configured: bool
    problem: str | None


class AgentService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        gateway: DataGateway,
        approvals: ApprovalService,
        knowledge: KnowledgeService,
        provider: ModelProvider | None = None,
        *,
        executes: bool = True,
    ) -> None:
        self._sessions = session_factory
        self._settings = settings
        self._executes = executes
        self.registry = load_registry()
        self._problem: str | None = None
        if provider is None:
            provider, self._problem = build_provider(settings)
        self._runtime = (
            AgentRuntime(
                session_factory,
                provider,
                self.registry,
                gateway,
                approvals,
                knowledge,
                default_model=settings.ai_model,
                budget_24h=settings.ai_budget_24h_usd,
            )
            if provider
            else None
        )
        self._active: set[UUID] = set()
        self._lock = threading.Lock()

    def status(self) -> AiStatus:
        model = self._settings.ai_model
        problem = None
        if self._runtime is None:
            problem = self._problem
        elif model not in PRICES:
            problem = (
                f"O preço do modelo {model} não é conhecido, e sem ele não há como limitar gastos. "
                f"Use um destes em AI_MODEL: {', '.join(PRICES)}."
            )
        return AiStatus(self._settings.ai_provider, model, problem is None, problem)

    def definition(self, code: str) -> AgentDefinition | None:
        return self.registry.get(code.upper())

    def set_status(
        self, db: Session, user: User, code: str, status: Literal["active", "paused"]
    ) -> Agent:
        agent = organization.get_agent(db, user.organization_id, code)
        if status == "active":
            self.runtime_for(agent)
        elif agent.status == "planned":
            raise Conflict("Este cargo ainda não foi ativado.")
        if agent.status != status:
            agent.status = status
            record_audit(
                db,
                organization_id=user.organization_id,
                actor_type="user",
                actor_id=user.id,
                event_type="agent.activated" if status == "active" else "agent.paused",
                entity_type="agent",
                entity_id=agent.id,
                details={"agent": agent.employee_code},
            )
            db.commit()
        return agent

    def start(self, db: Session, user: User, code: str, objective: str) -> UUID:
        agent = organization.get_agent(db, user.organization_id, code)
        runtime = self.runtime_for(agent)
        if agent.status != "active":
            raise Conflict(f"{agent.name} não está em atividade. Ative o cargo antes.")
        # A trava faz pedidos simultâneos contarem um de cada vez.
        db.execute(
            select(Organization.id).where(Organization.id == user.organization_id).with_for_update()
        )
        self.close_overdue(db, user.organization_id)
        running = db.scalar(
            select(func.count())
            .select_from(AgentRun)
            .where(
                AgentRun.organization_id == user.organization_id,
                AgentRun.status == "running",
                AgentRun.parent_run_id.is_(None),
                AgentRun.mission_id.is_(None),
            )
        )
        if (running or 0) >= self._settings.ai_max_concurrent_runs:
            raise TooManyAttempts("Já há tarefas demais em andamento. Aguarde uma terminar.")
        if spent_last_24h(db, user.organization_id) >= self._settings.ai_budget_24h_usd:
            raise Conflict("O limite de gasto com IA das últimas 24 horas acabou.")
        job = runtime.prepare(
            db,
            agent=agent,
            objective=objective,
            requested_by=user.id,
            requester_permissions=frozenset(user.permission_codes),
        )
        if not self._executes:
            db.get_one(AgentRun, job.run_id).queued_at = datetime.now(UTC)
            db.commit()
            return job.run_id
        db.commit()
        self._spawn(runtime, job)
        return job.run_id

    def run_queued(self, db: Session) -> int:
        """Começa o que a API deixou na fila. Outro worker não pega a mesma tarefa."""
        runs = db.scalars(
            select(AgentRun)
            .where(AgentRun.queued_at.is_not(None), AgentRun.status == "running")
            .order_by(AgentRun.queued_at)
            .with_for_update(skip_locked=True)
        ).all()
        jobs = []
        for run in runs:
            run.queued_at = None
            # A permissão vale na hora do trabalho, e não na hora do pedido.
            user = db.get_one(User, run.requested_by)
            permissions = frozenset(user.permission_codes) if user.is_active else frozenset()
            agent = db.get_one(Agent, run.agent_id)
            try:
                if AGENTS_RUN not in permissions:
                    raise Conflict("Quem pediu a tarefa não pode mais dar tarefas aos agentes.")
                runtime = self.runtime_for(agent)
            except AppError as error:
                run.status, run.error_code = "failed", "not_started"
                run.error_message = error.message
                run.finished_at = datetime.now(UTC)
                continue
            correlation_id.set(run.correlation_id)
            job = runtime.prepare(
                db,
                agent=agent,
                objective=run.objective,
                requested_by=user.id,
                requester_permissions=permissions,
                queued=run,
            )
            jobs.append((runtime, job))
        db.commit()
        for item in jobs:
            self._spawn(*item)
        return len(jobs)

    def _spawn(self, runtime: AgentRuntime, job: Job) -> None:
        with self._lock:
            self._active.add(job.run_id)
        context = contextvars.copy_context()
        threading.Thread(
            target=context.run, args=(self._work, runtime, job), daemon=True, name="agent-run"
        ).start()

    def cancel(self, db: Session, user: User, run_id: UUID) -> None:
        run = self.get_run(db, user.organization_id, run_id)
        if run.mission_id:
            raise Conflict("Cancele a missão, que inclui esta tarefa.")
        if run.parent_run_id:
            raise Conflict("Cancele a tarefa principal, que inclui esta.")
        if run.status != "running":
            raise Conflict("Esta tarefa já terminou.")
        if run.cancel_requested_at is None:
            run.cancel_requested_at = datetime.now(UTC)
            record_audit(
                db,
                organization_id=user.organization_id,
                actor_type="user",
                actor_id=user.id,
                event_type="agent.run_cancel_requested",
                entity_type="agent_run",
                entity_id=run.id,
            )
            db.commit()

    def close_overdue(self, db: Session, organization_id: UUID) -> None:
        """Encerra execuções cujo processo morreu sem registrar o fim. Quem chama confirma."""
        db.execute(
            update(AgentRun)
            .where(
                AgentRun.organization_id == organization_id,
                AgentRun.status == "running",
                AgentRun.deadline_at < datetime.now(UTC) - _GRACE,
            )
            .values(**_INTERRUPTED, finished_at=datetime.now(UTC))
        )

    def shutdown(self) -> None:
        with self._lock:
            active = list(self._active)
        if not active:
            return
        with self._sessions() as db:
            db.execute(
                update(AgentRun)
                .where(AgentRun.root_run_id.in_(active), AgentRun.status == "running")
                .values(**_INTERRUPTED, finished_at=datetime.now(UTC))
            )
            db.commit()

    def get_run(self, db: Session, organization_id: UUID, run_id: UUID) -> AgentRun:
        run = db.scalar(
            select(AgentRun)
            .where(AgentRun.id == run_id, AgentRun.organization_id == organization_id)
            .options(joinedload(AgentRun.agent), selectinload(AgentRun.steps))
        )
        if run is None:
            raise NotFound("Esta tarefa não existe.")
        return run

    def list_runs(
        self, db: Session, organization_id: UUID, *, agent: str | None, limit: int
    ) -> Sequence[AgentRun]:
        query = (
            select(AgentRun)
            .where(AgentRun.organization_id == organization_id)
            .order_by(AgentRun.created_at.desc(), AgentRun.id)
            .limit(limit)
            .options(joinedload(AgentRun.agent))
        )
        if agent:
            query = query.join(AgentRun.agent).where(Agent.employee_code == agent.upper())
        else:
            query = query.where(AgentRun.parent_run_id.is_(None), AgentRun.mission_id.is_(None))
        return db.scalars(query).all()

    def costs(self, db: Session, root_run_ids: Sequence[UUID]) -> dict[UUID, Decimal]:
        """Custo por execução pedida, incluindo o que ela delegou."""
        rows = db.execute(
            select(AgentRun.root_run_id, func.sum(LlmUsage.estimated_cost))
            .join(LlmUsage, LlmUsage.run_id == AgentRun.id)
            .where(AgentRun.root_run_id.in_(root_run_ids))
            .group_by(AgentRun.root_run_id)
        )
        return {root_run_id: cost for root_run_id, cost in rows}

    def _work(self, runtime: AgentRuntime, job: Job) -> None:
        try:
            runtime.execute(job)
        except Exception:
            # Só acontece se nem o encerramento pôde ser gravado; o prazo encerra depois.
            logger.exception("agent_run_not_recorded", extra={"run_id": str(job.run_id)})
        finally:
            with self._lock:
                self._active.discard(job.run_id)

    def runtime_for(self, agent: Agent) -> AgentRuntime:
        if agent.employee_code not in self.registry:
            raise Conflict("Este cargo ainda não tem instruções nem ferramentas definidas.")
        status = self.status()
        if self._runtime is None or status.problem:
            raise ServiceUnavailable(status.problem or "A IA não está disponível.")
        return self._runtime


_INTERRUPTED: dict[str, Any] = {
    "status": "failed",
    "error_code": "interrupted",
    "error_message": "A NEXUS foi encerrada antes de a tarefa terminar.",
}
