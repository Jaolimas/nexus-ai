from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.approvals.contracts import Risk
from backend.core.database import Base, CreatedAt, UuidPrimaryKey
from backend.identity.models import User
from backend.organization.models import Agent

ApprovalStatus = Literal[
    "pending",
    "executing",
    "executed",
    "failed",
    "uncertain",
    "rejected",
    "expired",
    "invalidated",
    "superseded",
    "cancelled",
    "blocked",
]
OPEN: tuple[ApprovalStatus, ...] = ("pending", "executing")


class ApprovalRequest(UuidPrimaryKey, CreatedAt, Base):
    """Uma ação exata à espera de uma pessoa, e o que aconteceu com ela.

    Um trigger no banco recusa mudar o que foi proposto, voltar de um estado final e apagar linhas.
    """

    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'executing', 'executed', 'failed', 'uncertain', 'rejected', "
            "'expired', 'invalidated', 'superseded', 'cancelled', 'blocked')",
            name="status",
        ),
        CheckConstraint("risk IN ('low', 'medium', 'high', 'critical')", name="risk"),
        CheckConstraint(
            "status NOT IN ('executing', 'executed', 'failed', 'uncertain', 'rejected') "
            "OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="decided",
        ),
        Index("ix_approval_requests_org_created", "organization_id", "created_at"),
        Index("ix_approval_requests_mission_id", "mission_id"),
        Index(
            "uq_approval_requests_run_position",
            "run_id",
            "position",
            unique=True,
            postgresql_where=text("replaces_id IS NULL"),
        ),
        Index("uq_approval_requests_replaces_id", "replaces_id", unique=True),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_runs.id"))
    mission_id: Mapped[UUID | None] = mapped_column(ForeignKey("missions.id"))
    position: Mapped[int]
    # Quem corrigiu o pedido, quando ele nasce da correção de outro.
    revised_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    replaces_id: Mapped[UUID | None] = mapped_column(ForeignKey("approval_requests.id"))
    action_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(300))
    reason: Mapped[str] = mapped_column(Text)
    # destination, subject, content e route: exatamente o que o executor recebe.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    payload_hash: Mapped[str] = mapped_column(String(64))
    risk: Mapped[Risk] = mapped_column(String(20))
    risk_reasons: Mapped[list[str]] = mapped_column(JSONB)
    status: Mapped[ApprovalStatus] = mapped_column(String(20))
    expires_at: Mapped[datetime]
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    comment: Mapped[str | None] = mapped_column(String(1000))
    idempotency_key: Mapped[UUID] = mapped_column(server_default=func.gen_random_uuid())
    finished_at: Mapped[datetime | None]
    outcome: Mapped[str | None] = mapped_column(String(1000))
    correlation_id: Mapped[UUID | None]

    agent: Mapped[Agent] = relationship()
    decider: Mapped[User | None] = relationship(foreign_keys=[decided_by])


class ApprovalPolicy(Base):
    """O que uma pessoa desligou. Sem linha, vale o padrão: permitido, com aprovação."""

    __tablename__ = "approval_policies"

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    action_type: Mapped[str] = mapped_column(String(50), primary_key=True)
    enabled: Mapped[bool]
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
