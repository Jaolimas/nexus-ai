from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base, CreatedAt, UuidPrimaryKey

AgentStatus = Literal["planned", "active", "paused"]
AgentRole = Literal["executive", "lead", "specialist"]


class Department(UuidPrimaryKey, CreatedAt, Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(SmallInteger)
    # A liderança pode ser de outro departamento: o CFO, do Executivo, lidera o Financeiro.
    lead_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", use_alter=True))

    lead: Mapped["Agent | None"] = relationship(foreign_keys=[lead_id], post_update=True)
    agents: Mapped[list["Agent"]] = relationship(
        back_populates="department",
        foreign_keys="Agent.department_id",
        order_by="Agent.employee_code",
    )


class Agent(UuidPrimaryKey, CreatedAt, Base):
    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("organization_id", "employee_code"),
        CheckConstraint("status IN ('planned', 'active', 'paused')", name="status"),
        CheckConstraint("role IN ('executive', 'lead', 'specialist')", name="role"),
        CheckConstraint("manager_id <> id", name="not_own_manager"),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))
    role: Mapped[AgentRole] = mapped_column(String(30))
    mission: Mapped[str] = mapped_column(String(500))
    department_id: Mapped[UUID] = mapped_column(ForeignKey("departments.id"), index=True)
    manager_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id"), index=True)
    # Cadastrar um cargo não o torna operante: a ativação exige configuração e testes.
    status: Mapped[AgentStatus] = mapped_column(String(30), server_default="planned")
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(
        server_default=text("now()"), onupdate=text("now()")
    )

    department: Mapped[Department] = relationship(
        back_populates="agents", foreign_keys=[department_id]
    )
    manager: Mapped["Agent | None"] = relationship(
        remote_side="Agent.id", foreign_keys=[manager_id], back_populates="reports"
    )
    reports: Mapped[list["Agent"]] = relationship(
        foreign_keys=[manager_id], back_populates="manager", order_by="Agent.employee_code"
    )
