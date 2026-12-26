"""A barreira entre o que um agente propõe e o que acontece fora da NEXUS.

    proposta -> risco -> pendente -> decisão da pessoa -> conferência -> execução única -> registro

Agentes só chegam até `propose`. Aprovar exige uma pessoa autenticada.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import exists, func, select, update
from sqlalchemy.orm import Session, joinedload, sessionmaker

from backend.agents.models import AgentRun
from backend.approvals.contracts import ProposedAction
from backend.approvals.executors import (
    ActionFailed,
    ActionUncertain,
    Executor,
    build_executors,
)
from backend.approvals.models import ApprovalPolicy, ApprovalRequest, ApprovalStatus
from backend.approvals.policy import (
    CRITICAL,
    EXECUTABLE,
    RAISED_BY_AGENT,
    assess,
    clean,
    payload_hash,
    without_secrets,
)
from backend.audit.service import record_audit, record_security_event
from backend.core.config import Settings
from backend.core.context import correlation_id
from backend.core.errors import Conflict, InvalidRequest, NotFound
from backend.identity.models import User
from backend.missions.models import MissionEvent
from backend.organization.models import Agent

logger = logging.getLogger(__name__)

# Bem acima do maior tempo que um executor pode levar.
_STUCK = timedelta(minutes=5)
_REVISABLE: tuple[ApprovalStatus, ...] = ("pending", "expired", "failed", "invalidated")


@dataclass(frozen=True)
class PolicyState:
    action_type: str
    enabled: bool
    problem: str | None
    route: str


class ApprovalService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        executors: Mapping[str, Executor] | None = None,
    ) -> None:
        self._sessions = session_factory
        self._lifetime = timedelta(hours=settings.approval_ttl_hours)
        self.executors = executors or build_executors(settings)

    # Agentes

    def propose(
        self,
        db: Session,
        *,
        agent: Agent,
        run_id: UUID,
        mission_id: UUID | None,
        actions: Sequence[ProposedAction],
    ) -> list[ApprovalRequest]:
        """Registra as ações de uma entrega, na transação de quem chama. Repetir não duplica."""
        if db.scalar(select(exists().where(ApprovalRequest.run_id == run_id))):
            return []
        created = []
        for position, action in enumerate(actions, start=1):
            if action.type == "other":
                continue
            try:
                action = clean(action)
            except ValueError:
                # Já foi conferido quando o agente respondeu; aqui só chega dado alterado.
                logger.warning("proposal_discarded", extra={"run_id": str(run_id)})
                continue
            request = self._build(db, agent.organization_id, action, run_id)
            request.agent_id = agent.id
            request.run_id = run_id
            request.mission_id = mission_id
            request.position = position
            db.add(request)
            db.flush()
            blocked = request.status == "blocked"
            self._record(
                db,
                request,
                "approval.blocked" if blocked else "approval.requested",
                f"Ação bloqueada: {request.description}"
                if blocked
                else f"{agent.name} pede a sua aprovação: {request.description}",
                agent=agent,
            )
            created.append(request)
        return created

    # Pessoas

    def approve(
        self,
        db: Session,
        user: User,
        request_id: UUID,
        seen_hash: str,
        comment: str,
        *,
        accept_high_risk: bool = False,
    ) -> ApprovalRequest:
        request = self._decidable(db, user, request_id, seen_hash)
        if request.risk == "high" and not accept_high_risk:
            raise Conflict("Esta ação tem risco alto. Confirme que leu os motivos.")
        executor = self.executors[request.action_type]
        if not self._enabled(db, user.organization_id, request.action_type):
            raise Conflict("Este tipo de ação está desligado. Ligue-o antes de aprovar.")
        if executor.problem:
            raise Conflict(executor.problem)
        if request.payload["route"] != executor.route:
            raise Conflict(
                "A configuração do envio mudou desde o pedido. Use Corrigir para gerar outro."
            )
        if request.action_type == "send_email" and not request.payload["destination"]:
            raise Conflict("Falta o destinatário. Use Corrigir para preenchê-lo.")
        self._decide(request, user, "executing", comment)
        self._record(
            db, request, "approval.approved", f"Você aprovou: {request.description}", user=user
        )
        # A decisão vale antes de qualquer efeito: outra aprovação já encontra a ação em execução.
        db.commit()
        self._execute(request.id, executor, request.payload, request.idempotency_key)
        return self.get(db, user.organization_id, request_id)

    def reject(
        self, db: Session, user: User, request_id: UUID, seen_hash: str, comment: str
    ) -> ApprovalRequest:
        request = self._decidable(db, user, request_id, seen_hash)
        self._decide(request, user, "rejected", comment)
        request.finished_at = datetime.now(UTC)
        self._record(
            db, request, "approval.rejected", f"Você recusou: {request.description}", user=user
        )
        db.commit()
        return request

    def revise(
        self, db: Session, user: User, request_id: UUID, changes: dict[str, str]
    ) -> ApprovalRequest:
        """Troca o pedido por outro, que precisa da própria aprovação. O original fica guardado."""
        self.expire(db)
        old = self._locked(db, user.organization_id, request_id)
        if old.status not in _REVISABLE:
            raise Conflict("Este pedido não pode mais ser corrigido.")
        try:
            action = clean(
                ProposedAction.model_validate(
                    {
                        "type": old.action_type,
                        "description": old.description,
                        "reason": old.reason,
                        "risk": old.risk if RAISED_BY_AGENT in old.risk_reasons else "low",
                        **changes,
                    }
                )
            )
        except ValueError as error:
            raise InvalidRequest(str(error)) from error
        new = self._build(db, user.organization_id, action, old.run_id)
        if new.status == "blocked":
            raise InvalidRequest(new.outcome or "Esta ação não é permitida.")
        new.agent_id, new.run_id = old.agent_id, old.run_id
        new.mission_id, new.position = old.mission_id, old.position
        new.replaces_id, new.revised_by = old.id, user.id
        old.status = "superseded"
        old.finished_at = datetime.now(UTC)
        db.add(new)
        db.flush()
        self._record(
            db,
            new,
            "approval.revised",
            f"Você corrigiu o pedido: {new.description}",
            user=user,
            details={"replaces": str(old.id)},
        )
        db.commit()
        return self.get(db, user.organization_id, new.id)

    def policies(self, db: Session, organization_id: UUID) -> list[PolicyState]:
        disabled = set(
            db.scalars(
                select(ApprovalPolicy.action_type).where(
                    ApprovalPolicy.organization_id == organization_id,
                    ApprovalPolicy.enabled.is_(False),
                )
            )
        )
        return [
            PolicyState(name, name not in disabled, executor.problem, executor.route)
            for name, executor in self.executors.items()
        ]

    def set_policy(self, db: Session, user: User, action_type: str, enabled: bool) -> None:
        if action_type in CRITICAL:
            raise Conflict("Ações críticas ficam sempre bloqueadas.")
        if action_type not in EXECUTABLE:
            raise NotFound("Este tipo de ação não existe.")
        policy = db.get(ApprovalPolicy, (user.organization_id, action_type))
        if enabled == (policy is None or policy.enabled):
            return
        if policy is None:
            policy = ApprovalPolicy(organization_id=user.organization_id, action_type=action_type)
            db.add(policy)
        policy.enabled = enabled
        policy.updated_by = user.id
        record_audit(
            db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=user.id,
            event_type="approval.policy_enabled" if enabled else "approval.policy_disabled",
            entity_type="approval_policy",
            details={"action": action_type},
        )
        db.commit()

    # Leitura

    def get(self, db: Session, organization_id: UUID, request_id: UUID) -> ApprovalRequest:
        request: ApprovalRequest | None = db.scalar(
            self._query(organization_id)
            .where(ApprovalRequest.id == request_id)
            .execution_options(populate_existing=True)
        )
        if request is None:
            raise NotFound("Este pedido não existe.")
        return request

    def pending(self, db: Session, organization_id: UUID) -> Sequence[ApprovalRequest]:
        """As que esperam uma pessoa, começando pela que vence antes."""
        return db.scalars(
            self._query(organization_id)
            .where(ApprovalRequest.status == "pending")
            .order_by(ApprovalRequest.expires_at, ApprovalRequest.id)
        ).all()

    def history(self, db: Session, organization_id: UUID, limit: int) -> Sequence[ApprovalRequest]:
        return db.scalars(
            self._query(organization_id)
            .where(ApprovalRequest.status != "pending")
            .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id)
            .limit(limit)
        ).all()

    def of_mission(self, db: Session, mission_id: UUID) -> Sequence[ApprovalRequest]:
        return self._current(db, ApprovalRequest.mission_id == mission_id)

    def of_run(self, db: Session, run_id: UUID) -> Sequence[ApprovalRequest]:
        return self._current(db, ApprovalRequest.run_id == run_id)

    def count_pending(self, db: Session, organization_id: UUID) -> int:
        return (
            db.scalar(
                select(func.count())
                .select_from(ApprovalRequest)
                .where(
                    ApprovalRequest.organization_id == organization_id,
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.expires_at > datetime.now(UTC),
                )
            )
            or 0
        )

    # Manutenção

    def expire(self, db: Session) -> None:
        """Vence o que passou do prazo e encerra execuções cujo processo morreu. Confirma no fim."""
        now = datetime.now(UTC)
        overdue = db.scalars(
            select(ApprovalRequest)
            .where(ApprovalRequest.status == "pending", ApprovalRequest.expires_at <= now)
            .with_for_update(skip_locked=True)
        ).all()
        for request in overdue:
            request.status, request.finished_at = "expired", now
            self._record(db, request, "approval.expired", f"Venceu: {request.description}")
        stuck = db.scalars(
            select(ApprovalRequest)
            .where(ApprovalRequest.status == "executing", ApprovalRequest.decided_at < now - _STUCK)
            .with_for_update(skip_locked=True)
        ).all()
        for request in stuck:
            self._settle(
                db,
                request,
                "uncertain",
                "A NEXUS parou durante a execução. Confira no destino se a ação aconteceu.",
            )
        db.commit()

    @staticmethod
    def cancel_for_mission(db: Session, mission_id: UUID) -> None:
        """Uma missão encerrada não deixa ações à espera. Na transação de quem chama."""
        db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.mission_id == mission_id, ApprovalRequest.status == "pending")
            .values(status="cancelled", finished_at=datetime.now(UTC))
        )

    # Apoio

    def _build(
        self, db: Session, organization_id: UUID, action: ProposedAction, run_id: UUID
    ) -> ApprovalRequest:
        confidential = db.scalar(select(AgentRun.confidential).where(AgentRun.id == run_id))
        assessment = assess(action, confidential=bool(confidential))
        blocked = assessment.blocked
        if not blocked and not self._enabled(db, organization_id, action.type):
            blocked = "Este tipo de ação está desligado na Central de Aprovações."
        action = without_secrets(action)
        executor = self.executors.get(action.type)
        payload = {
            "destination": action.destination,
            "subject": action.subject,
            "content": action.content,
            "route": executor.route if executor else "",
        }
        now = datetime.now(UTC)
        return ApprovalRequest(
            organization_id=organization_id,
            action_type=action.type,
            description=action.description,
            reason=action.reason,
            payload=payload,
            payload_hash=payload_hash(organization_id, action.type, payload),
            risk=assessment.risk,
            risk_reasons=assessment.reasons,
            status="blocked" if blocked else "pending",
            outcome=blocked,
            expires_at=now + self._lifetime,
            finished_at=now if blocked else None,
            correlation_id=correlation_id.get(),
        )

    def _decidable(
        self, db: Session, user: User, request_id: UUID, seen_hash: str
    ) -> ApprovalRequest:
        self.expire(db)
        request = self._locked(db, user.organization_id, request_id)
        if request.status == "expired":
            raise Conflict("O prazo deste pedido venceu. Use Corrigir para gerar outro.")
        if request.status != "pending":
            raise Conflict("Este pedido já foi decidido.")
        current = payload_hash(user.organization_id, request.action_type, request.payload)
        if current != request.payload_hash:
            request.status, request.finished_at = "invalidated", datetime.now(UTC)
            request.outcome = "O conteúdo mudou depois do pedido, e a aprovação foi impedida."
            self._record(db, request, "approval.invalidated", "Um pedido alterado foi invalidado.")
            record_security_event(
                db,
                event_type="approval.payload_changed",
                severity="critical",
                organization_id=user.organization_id,
                user_id=user.id,
                details={"approval_id": str(request.id)},
            )
            db.commit()
            raise Conflict(request.outcome)
        if seen_hash != current:
            raise Conflict("O pedido não é mais o que você abriu. Leia a versão atual.")
        return request

    @staticmethod
    def _decide(request: ApprovalRequest, user: User, status: ApprovalStatus, comment: str) -> None:
        request.status = status
        request.decided_by = user.id
        request.decided_at = datetime.now(UTC)
        request.comment = comment or None

    def _execute(
        self, request_id: UUID, executor: Executor, payload: dict[str, Any], key: UUID
    ) -> None:
        status: ApprovalStatus
        try:
            status, outcome = "executed", executor.run(payload, key)
        except ActionFailed as error:
            status, outcome = "failed", str(error)
        except ActionUncertain as error:
            status, outcome = "uncertain", f"{error} Confira no destino se a ação aconteceu."
        except Exception:
            logger.exception("action_crashed", extra={"approval_id": str(request_id)})
            status = "uncertain"
            outcome = "A execução parou por um erro interno. Confira no destino se ela aconteceu."
        with self._sessions() as db:
            request = db.get_one(ApprovalRequest, request_id, with_for_update=True)
            # Se demorou demais, outro processo já a encerrou como incerta.
            if request.status == "executing":
                self._settle(db, request, status, outcome)
                db.commit()

    def _settle(
        self, db: Session, request: ApprovalRequest, status: ApprovalStatus, outcome: str
    ) -> None:
        request.status = status
        request.outcome = outcome[:1000]
        request.finished_at = datetime.now(UTC)
        event = "action.executed" if status == "executed" else "action.failed"
        text = {
            "executed": "Ação executada",
            "failed": "A ação falhou e não teve efeito",
        }.get(status, "Não foi possível confirmar a ação")
        self._record(
            db, request, event, f"{text}: {request.description}", details={"status": status}
        )

    @staticmethod
    def _enabled(db: Session, organization_id: UUID, action_type: str) -> bool:
        policy = db.get(ApprovalPolicy, (organization_id, action_type), populate_existing=True)
        return policy is None or policy.enabled

    @staticmethod
    def _query(organization_id: UUID) -> Any:
        return (
            select(ApprovalRequest)
            .where(ApprovalRequest.organization_id == organization_id)
            .options(joinedload(ApprovalRequest.agent), joinedload(ApprovalRequest.decider))
        )

    @staticmethod
    def _current(db: Session, condition: Any) -> Sequence[ApprovalRequest]:
        return db.scalars(
            select(ApprovalRequest)
            .where(condition, ApprovalRequest.status != "superseded")
            .order_by(ApprovalRequest.created_at, ApprovalRequest.position)
            .options(joinedload(ApprovalRequest.agent), joinedload(ApprovalRequest.decider))
        ).all()

    @staticmethod
    def _locked(db: Session, organization_id: UUID, request_id: UUID) -> ApprovalRequest:
        request = db.scalar(
            select(ApprovalRequest)
            .where(
                ApprovalRequest.id == request_id,
                ApprovalRequest.organization_id == organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if request is None:
            raise NotFound("Este pedido não existe.")
        return request

    @staticmethod
    def _record(
        db: Session,
        request: ApprovalRequest,
        event: str,
        text: str,
        *,
        user: User | None = None,
        agent: Agent | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Auditoria sem o conteúdo, que fica no pedido; o hash liga um ao outro."""
        actor = user or agent
        record_audit(
            db,
            organization_id=request.organization_id,
            actor_type="user" if user else "agent" if agent else "system",
            actor_id=actor.id if actor else None,
            event_type=event,
            entity_type="approval_request",
            entity_id=request.id,
            details={
                "action": request.action_type,
                "risk": request.risk,
                "payload_hash": request.payload_hash,
                **(details or {}),
            },
        )
        if request.mission_id:
            db.add(
                MissionEvent(
                    mission_id=request.mission_id,
                    kind=event.replace(".", "_"),
                    message=text[:500],
                )
            )
