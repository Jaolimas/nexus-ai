from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base, CreatedAt, UuidPrimaryKey
from backend.organization.models import Agent

RunStatus = Literal["running", "completed", "needs_review", "blocked", "failed", "cancelled"]
StepStatus = Literal["ok", "error", "denied"]
# "direct" é uma tarefa avulsa; os demais são etapas de uma missão.
RunPurpose = Literal["direct", "plan", "plan_review", "task", "review", "report"]


class AgentRun(UuidPrimaryKey, CreatedAt, Base):
    """Uma tarefa dada a um agente, por uma pessoa ou por outro agente."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'completed', 'needs_review', 'blocked', 'failed', 'cancelled')",
            name="status",
        ),
        CheckConstraint("(status = 'running') = (finished_at IS NULL)", name="finished"),
        CheckConstraint(
            "purpose IN ('direct', 'plan', 'plan_review', 'task', 'review', 'report')",
            name="purpose",
        ),
        CheckConstraint("(purpose = 'direct') = (mission_id IS NULL)", name="mission"),
        Index("ix_agent_runs_mission_id", "mission_id"),
        Index("ix_agent_runs_org_created", "organization_id", "created_at"),
        Index("ix_agent_runs_root_run_id", "root_run_id"),
        Index("ix_agent_runs_agent_id", "agent_id"),
        Index("ix_agent_runs_org_finished", "organization_id", "finished_at"),
        # Lida a cada atualização de tela; quase sempre vazia.
        Index(
            "ix_agent_runs_running",
            "organization_id",
            "deadline_at",
            postgresql_where=text("status = 'running'"),
        ),
        Index("ix_agent_runs_queued", "queued_at", postgresql_where=text("queued_at IS NOT NULL")),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    parent_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    # A execução que a pessoa pediu; aponta para si mesma quando não há delegação.
    root_run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_runs.id"))
    mission_id: Mapped[UUID | None] = mapped_column(ForeignKey("missions.id"))
    mission_task_id: Mapped[UUID | None] = mapped_column(ForeignKey("mission_tasks.id"))
    purpose: Mapped[RunPurpose] = mapped_column(String(20), server_default="direct")
    # Versão do plano ou da entrega. Uma falha técnica repete a mesma versão.
    attempt: Mapped[int] = mapped_column(server_default="1")
    # Dados entregues ao agente junto com o pedido.
    briefing: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    status: Mapped[RunStatus] = mapped_column(String(30), server_default="running")
    objective: Mapped[str] = mapped_column(Text)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    error_code: Mapped[str | None] = mapped_column(String(50))
    error_message: Mapped[str | None] = mapped_column(String(500))
    provider: Mapped[str] = mapped_column(String(50))
    model: Mapped[str] = mapped_column(String(100))
    definition_version: Mapped[int]
    instructions_hash: Mapped[str] = mapped_column(String(16))
    deadline_at: Mapped[datetime]
    # Preenchido enquanto espera o processo de trabalho.
    queued_at: Mapped[datetime | None]
    cancel_requested_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    correlation_id: Mapped[UUID | None]
    # Leu, ou recebeu de quem leu, um documento que nem todos podem ver.
    confidential: Mapped[bool] = mapped_column(server_default=false())
    # Memórias entregues ao agente: [{"ref": "M1", "id": "..."}]. O texto fica só na memória.
    memories: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    trace_exported_at: Mapped[datetime | None]

    agent: Mapped[Agent] = relationship()
    steps: Mapped[list["AgentRunStep"]] = relationship(
        order_by="AgentRunStep.position", foreign_keys="AgentRunStep.run_id"
    )


class AgentRunStep(UuidPrimaryKey, CreatedAt, Base):
    """Cada ferramenta que o agente chamou, inclusive as recusadas."""

    __tablename__ = "agent_run_steps"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'error', 'denied')", name="status"),
        UniqueConstraint("run_id", "position"),
        Index(
            "ix_agent_run_steps_data_record_id",
            "data_record_id",
            postgresql_where=text("data_record_id IS NOT NULL"),
        ),
    )

    run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_runs.id"))
    position: Mapped[int]
    tool: Mapped[str] = mapped_column(String(100))
    # Preenchida quando a ferramenta é uma skill: diz qual código produziu o resultado.
    skill_version: Mapped[int | None]
    arguments: Mapped[Any] = mapped_column(JSONB)
    result: Mapped[Any] = mapped_column(JSONB)
    status: Mapped[StepStatus] = mapped_column(String(20))
    child_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    # A leitura externa que sustenta a resposta, com o original recebido da fonte.
    data_record_id: Mapped[UUID | None] = mapped_column(ForeignKey("data_records.id"))
    duration_ms: Mapped[int]


class LlmUsage(UuidPrimaryKey, CreatedAt, Base):
    __tablename__ = "llm_usage"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'error')", name="status"),
        Index("ix_llm_usage_org_created", "organization_id", "created_at"),
        Index("ix_llm_usage_run_id", "run_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_runs.id"))
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"))
    provider: Mapped[str] = mapped_column(String(50))
    model: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    cached_tokens: Mapped[int]
    cache_write_tokens: Mapped[int]
    reasoning_tokens: Mapped[int]
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    currency: Mapped[str] = mapped_column(String(3), server_default="USD")
    latency_ms: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(50))
