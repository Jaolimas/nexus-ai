from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base, CreatedAt, UuidPrimaryKey
from backend.organization.models import Agent

MissionStatus = Literal[
    "planning",
    "awaiting_approval",
    "awaiting_actions",
    "running",
    "interrupted",
    "completed",
    "partial",
    "failed",
    "cancelled",
]
TaskStatus = Literal[
    "pending", "running", "in_review", "completed", "failed", "skipped", "cancelled"
]
WORKING: tuple[MissionStatus, ...] = ("planning", "running")
FINISHED: tuple[MissionStatus, ...] = ("completed", "partial", "failed", "cancelled")


class Mission(UuidPrimaryKey, CreatedAt, Base):
    """Um objetivo que passa por vários agentes, com plano aprovado por uma pessoa."""

    __tablename__ = "missions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning', 'awaiting_approval', 'awaiting_actions', 'running', "
            "'interrupted', 'completed', 'partial', 'failed', 'cancelled')",
            name="status",
        ),
        CheckConstraint(
            "(status IN ('completed', 'partial', 'failed', 'cancelled')) "
            "= (finished_at IS NOT NULL)",
            name="finished",
        ),
        CheckConstraint("budget_usd > 0", name="budget"),
        CheckConstraint("(workflow_code IS NULL) = (workflow_version IS NULL)", name="workflow"),
        Index("ix_missions_org_workflow", "organization_id", "workflow_code", "created_at"),
        Index("ix_missions_org_created", "organization_id", "created_at"),
        Index("ix_missions_org_finished", "organization_id", "finished_at"),
        Index(
            "ix_missions_working",
            "organization_id",
            postgresql_where=text("status IN ('planning', 'running')"),
        ),
        Index("ix_missions_queued", "queued_at", postgresql_where=text("queued_at IS NOT NULL")),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(255))
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[MissionStatus] = mapped_column(String(30), server_default="planning")
    budget_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    # O modelo que criou a missão. Nulo quando o plano é do CEO desde o começo.
    workflow_code: Mapped[str | None] = mapped_column(String(50))
    workflow_version: Mapped[int | None]
    plan_version: Mapped[int] = mapped_column(server_default="0")
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    plan_review: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    message: Mapped[str | None] = mapped_column(String(500))
    correlation_id: Mapped[UUID | None]
    # Quem executa agora. Um processo que perdeu a posse não grava mais nada na missão.
    execution_id: Mapped[UUID | None]
    heartbeat_at: Mapped[datetime | None]
    # Preenchidos enquanto a missão espera o processo de trabalho.
    queued_at: Mapped[datetime | None]
    queued_resume: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    cancel_requested_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    trace_exported_at: Mapped[datetime | None]

    tasks: Mapped[list["MissionTask"]] = relationship(order_by="MissionTask.position")


class MissionTask(UuidPrimaryKey, CreatedAt, Base):
    __tablename__ = "mission_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'in_review', 'completed', 'failed', 'skipped', "
            "'cancelled')",
            name="status",
        ),
        UniqueConstraint("mission_id", "plan_version", "key"),
    )

    mission_id: Mapped[UUID] = mapped_column(ForeignKey("missions.id"))
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"))
    plan_version: Mapped[int]
    key: Mapped[str] = mapped_column(String(10))
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    acceptance_criteria: Mapped[list[str]] = mapped_column(JSONB)
    required: Mapped[bool]
    status: Mapped[TaskStatus] = mapped_column(String(20), server_default="pending")
    error_message: Mapped[str | None] = mapped_column(String(500))
    completed_at: Mapped[datetime | None]

    agent: Mapped[Agent] = relationship()
    depends_on: Mapped[list["MissionTask"]] = relationship(
        secondary="mission_task_dependencies",
        primaryjoin="MissionTask.id == MissionTaskDependency.task_id",
        secondaryjoin="MissionTask.id == MissionTaskDependency.depends_on_id",
        order_by="MissionTask.position",
    )


class MissionTaskDependency(Base):
    __tablename__ = "mission_task_dependencies"
    __table_args__ = (CheckConstraint("task_id <> depends_on_id", name="other_task"),)

    task_id: Mapped[UUID] = mapped_column(ForeignKey("mission_tasks.id"), primary_key=True)
    depends_on_id: Mapped[UUID] = mapped_column(ForeignKey("mission_tasks.id"), primary_key=True)


class MissionEvent(CreatedAt, Base):
    """Linha do tempo da missão. O id crescente permite retomar o acompanhamento."""

    __tablename__ = "mission_events"
    __table_args__ = (Index("ix_mission_events_mission_id_id", "mission_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    mission_id: Mapped[UUID] = mapped_column(ForeignKey("missions.id"))
    kind: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(String(500))
