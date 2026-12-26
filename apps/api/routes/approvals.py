from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.dependencies.core import ApprovalsDep, DbDep, MissionsDep, require_permission
from apps.api.routes.organization import AgentRef
from backend.agents.models import AgentRun
from backend.approvals.contracts import Risk
from backend.approvals.models import ApprovalRequest, ApprovalStatus
from backend.approvals.policy import CRITICAL, EXECUTABLE, SPECS
from backend.identity.models import User, UserSession
from backend.identity.rbac import (
    APPROVALS_DECIDE,
    APPROVALS_MANAGE,
    APPROVALS_READ,
    KNOWLEDGE_MANAGE,
)
from backend.knowledge.access import require_confidential

router = APIRouter(prefix="/approvals", tags=["approvals"])

ReaderDep = Annotated[UserSession, Depends(require_permission(APPROVALS_READ))]
DeciderDep = Annotated[UserSession, Depends(require_permission(APPROVALS_DECIDE))]
ManagerDep = Annotated[UserSession, Depends(require_permission(APPROVALS_MANAGE))]

_CLIP = 2000


class Approval(BaseModel):
    id: UUID
    agent: AgentRef
    run_id: UUID
    mission_id: UUID | None
    action_type: str
    action_label: str
    description: str
    reason: str
    destination: str
    subject: str
    content: str
    # Só no histórico: o texto completo continua no banco.
    content_clipped: bool
    route: str
    payload_hash: str
    risk: Risk
    risk_reasons: list[str]
    consequence: str
    status: ApprovalStatus
    # A pessoa mudou o que o agente propôs.
    revised: bool
    created_at: datetime
    expires_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    comment: str | None
    outcome: str | None

    @classmethod
    def build(cls, item: ApprovalRequest, *, clip: bool = False) -> Self:
        spec, payload = SPECS[item.action_type], item.payload
        clipped = clip and len(payload["content"]) > _CLIP
        return cls(
            **{
                name: getattr(item, name)
                for name in (
                    "id",
                    "run_id",
                    "mission_id",
                    "action_type",
                    "description",
                    "reason",
                    "payload_hash",
                    "risk",
                    "risk_reasons",
                    "status",
                    "created_at",
                    "expires_at",
                    "decided_at",
                    "comment",
                    "outcome",
                )
            },
            agent=AgentRef.from_agent(item.agent),
            action_label=spec.label,
            consequence=spec.consequence,
            destination=payload["destination"],
            subject=payload["subject"],
            content=payload["content"][:_CLIP] if clipped else payload["content"],
            content_clipped=clipped,
            route=payload["route"],
            revised=item.revised_by is not None,
            decided_by=item.decider.display_name if item.decider else None,
        )


def readable(db: Session, user: User, items: Sequence[ApprovalRequest]) -> list[ApprovalRequest]:
    """Tira os pedidos escritos a partir de documentos que a pessoa não alcança."""
    if KNOWLEDGE_MANAGE in user.permission_codes:
        return list(items)
    hidden = set(
        db.scalars(
            select(AgentRun.id).where(
                AgentRun.id.in_([item.run_id for item in items]), AgentRun.confidential
            )
        )
    )
    return [item for item in items if item.run_id not in hidden]


def _require_readable(
    request_id: UUID, db: DbDep, session: ReaderDep, approvals: ApprovalsDep
) -> None:
    item = approvals.get(db, session.user.organization_id, request_id)
    require_confidential(session.user, not readable(db, session.user, [item]))


class Policy(BaseModel):
    action_type: str
    label: str
    enabled: bool
    # O que falta configurar no .env. Nunca traz o valor.
    problem: str | None
    route: str
    # Limite do conteúdo, para o formulário de correção.
    max_content: int


class ApprovalCenter(BaseModel):
    pending: list[Approval]
    history: list[Approval]
    policies: list[Policy]
    always_blocked: list[str]


class PendingCount(BaseModel):
    pending: int


class Decision(BaseModel):
    # O hash do que a pessoa leu. Se o pedido for outro, a decisão não vale.
    payload_hash: str = Field(min_length=64, max_length=64)
    comment: str = Field(default="", max_length=1000)

    @field_validator("comment")
    @classmethod
    def clean_comment(cls, value: str) -> str:
        return value.replace("\x00", "").strip()


class ApproveDecision(Decision):
    accept_high_risk: bool = False


class Revision(BaseModel):
    destination: str = Field(max_length=1000)
    subject: str = Field(max_length=500)
    content: str = Field(max_length=100_000)


class PolicyChange(BaseModel):
    enabled: bool


Readable = Depends(_require_readable)


@router.get("")
def read_approvals(
    db: DbDep,
    session: ReaderDep,
    approvals: ApprovalsDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> ApprovalCenter:
    organization_id = session.user.organization_id
    approvals.expire(db)
    return ApprovalCenter(
        pending=[
            Approval.build(item)
            for item in readable(db, session.user, approvals.pending(db, organization_id))
        ],
        history=[
            Approval.build(item, clip=True)
            for item in readable(db, session.user, approvals.history(db, organization_id, limit))
        ],
        policies=[
            Policy(
                **vars(state),
                label=EXECUTABLE[state.action_type].label,
                max_content=EXECUTABLE[state.action_type].max_content,
            )
            for state in approvals.policies(db, organization_id)
        ],
        always_blocked=[spec.label for spec in CRITICAL.values()],
    )


@router.get("/count")
def count_approvals(db: DbDep, session: ReaderDep, approvals: ApprovalsDep) -> PendingCount:
    return PendingCount(pending=approvals.count_pending(db, session.user.organization_id))


@router.get("/{request_id}", dependencies=[Readable])
def read_approval(
    request_id: UUID, db: DbDep, session: ReaderDep, approvals: ApprovalsDep
) -> Approval:
    """Com o texto completo, que o histórico corta."""
    return Approval.build(approvals.get(db, session.user.organization_id, request_id))


@router.post("/{request_id}/approve", dependencies=[Readable])
def approve(
    request_id: UUID,
    body: ApproveDecision,
    db: DbDep,
    session: DeciderDep,
    approvals: ApprovalsDep,
    missions: MissionsDep,
) -> Approval:
    """Aprova e executa uma única vez. A resposta traz o que aconteceu de verdade."""
    item = approvals.approve(
        db,
        session.user,
        request_id,
        body.payload_hash,
        body.comment,
        accept_high_risk=body.accept_high_risk,
    )
    result = Approval.build(item)
    missions.continue_waiting(db)
    return result


@router.post("/{request_id}/reject", dependencies=[Readable])
def reject(
    request_id: UUID,
    body: Decision,
    db: DbDep,
    session: DeciderDep,
    approvals: ApprovalsDep,
    missions: MissionsDep,
) -> Approval:
    item = approvals.reject(db, session.user, request_id, body.payload_hash, body.comment)
    result = Approval.build(item)
    missions.continue_waiting(db)
    return result


@router.post("/{request_id}/revise", dependencies=[Readable])
def revise(
    request_id: UUID,
    body: Revision,
    db: DbDep,
    session: DeciderDep,
    approvals: ApprovalsDep,
) -> Approval:
    changes: dict[str, Any] = body.model_dump()
    return Approval.build(approvals.revise(db, session.user, request_id, changes))


@router.put("/policies/{action_type}")
def change_policy(
    action_type: str,
    body: PolicyChange,
    db: DbDep,
    session: ManagerDep,
    approvals: ApprovalsDep,
) -> PolicyChange:
    approvals.set_policy(db, session.user, action_type, body.enabled)
    return body
