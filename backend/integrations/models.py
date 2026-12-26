from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base, CreatedAt, UuidPrimaryKey

# "empty": a fonte respondeu que não há o que foi pedido. "stale": serviu um dado antigo guardado.
CallStatus = Literal["running", "ok", "empty", "error", "cache", "stale"]


class DataRecord(UuidPrimaryKey, Base):
    """Uma leitura de fonte pública, com o original e a origem. Serve de cache e de prova.

    Não pertence a uma organização, porque são dados públicos. Quem consultou o quê fica em
    `integration_calls` e nas etapas dos agentes, que pertencem.
    """

    __tablename__ = "data_records"
    __table_args__ = (Index("ix_data_records_query", "connector", "query_key", "fetched_at"),)

    connector: Mapped[str] = mapped_column(String(50))
    connector_version: Mapped[int]
    query_key: Mapped[str] = mapped_column(String(64))
    query: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source_url: Mapped[str] = mapped_column(String(1000))
    fetched_at: Mapped[datetime]
    published_at: Mapped[datetime | None]
    raw: Mapped[Any] = mapped_column(JSONB)
    data: Mapped[Any] = mapped_column(JSONB)
    warnings: Mapped[list[str]] = mapped_column(JSONB)


class IntegrationCall(UuidPrimaryKey, CreatedAt, Base):
    """Cada consulta, inclusive as atendidas pelo cache. Sustenta os limites de uso e a tela."""

    __tablename__ = "integration_calls"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'ok', 'empty', 'error', 'cache', 'stale')", name="status"
        ),
        Index("ix_integration_calls_connector_created", "connector", "created_at"),
        Index("ix_integration_calls_created_at", "created_at"),
        Index(
            "ix_integration_calls_record_id",
            "record_id",
            postgresql_where=text("record_id IS NOT NULL"),
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    connector: Mapped[str] = mapped_column(String(50))
    status: Mapped[CallStatus] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(50))
    record_id: Mapped[UUID | None] = mapped_column(ForeignKey("data_records.id"))
    duration_ms: Mapped[int | None]


class IntegrationSetting(Base):
    """Escolha de uma pessoa. Sem registro, a integração está ligada."""

    __tablename__ = "integration_settings"

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    connector: Mapped[str] = mapped_column(String(50), primary_key=True)
    enabled: Mapped[bool]
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
