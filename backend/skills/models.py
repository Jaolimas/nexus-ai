from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base, CreatedAt


class SkillVersion(CreatedAt, Base):
    """Histórico das versões publicadas. O código fica no repositório; aqui fica a prova de qual."""

    __tablename__ = "skill_versions"
    __table_args__ = (CheckConstraint("version > 0", name="version"),)

    skill_code: Mapped[str] = mapped_column(String(50), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    fingerprint: Mapped[str] = mapped_column(String(64))
    input_schema: Mapped[dict[str, Any]] = mapped_column(JSONB)
    output_schema: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AgentSkill(Base):
    """Escolha de uma pessoa sobre uma skill de um agente. Sem registro, vale a definição dele."""

    __tablename__ = "agent_skills"

    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"), primary_key=True)
    skill_code: Mapped[str] = mapped_column(String(50), primary_key=True)
    enabled: Mapped[bool]
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
