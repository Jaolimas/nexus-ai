from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Computed,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from backend.core.database import Base, CreatedAt, UuidPrimaryKey, Vector
from backend.identity.models import User
from backend.knowledge.embeddings import DIMENSION
from backend.organization.models import Agent, Department

# internal: todos os agentes. confidential: só os departamentos escolhidos. restricted: só pessoas.
Classification = Literal["internal", "confidential", "restricted"]
DocumentStatus = Literal["active", "deleted"]
MemoryScope = Literal["agent", "department", "company"]
MemoryKind = Literal["preference", "learning", "decision", "fact"]
MemoryStatus = Literal["proposed", "active", "rejected", "superseded", "deleted"]


class Searchable:
    """Texto pesquisável por palavras e, quando há um modelo, por significado."""

    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(DIMENSION), deferred=True)
    # Vetores de modelos diferentes não se comparam: a busca só usa os do modelo atual.
    embedding_model: Mapped[str | None] = mapped_column(String(100))

    @declared_attr
    def words(self) -> Mapped[Any]:
        return mapped_column(
            TSVECTOR, Computed("to_tsvector('portuguese', content)", persisted=True), deferred=True
        )


class Document(UuidPrimaryKey, CreatedAt, Base):
    """Um documento da empresa. O arquivo original não é guardado, só o texto em trechos."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('internal', 'confidential', 'restricted')", name="classification"
        ),
        CheckConstraint("status IN ('active', 'deleted')", name="status"),
        CheckConstraint("(status = 'deleted') = (deleted_at IS NOT NULL)", name="deleted"),
        Index("ix_documents_org_created", "organization_id", "created_at"),
        Index(
            "uq_documents_org_hash",
            "organization_id",
            "content_hash",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    # De onde o documento veio, nas palavras de quem o enviou.
    source: Mapped[str] = mapped_column(String(300))
    file_name: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(20))
    content_hash: Mapped[str] = mapped_column(String(64))
    classification: Mapped[Classification] = mapped_column(String(20))
    status: Mapped[DocumentStatus] = mapped_column(String(20), server_default="active")
    # Dados sensíveis mascarados antes de gravar.
    masked: Mapped[int] = mapped_column(server_default="0")
    expires_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]

    uploader: Mapped[User] = relationship()
    departments: Mapped[list[Department]] = relationship(
        secondary="document_departments", order_by=Department.position
    )


class DocumentDepartment(Base):
    __tablename__ = "document_departments"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    department_id: Mapped[UUID] = mapped_column(ForeignKey("departments.id"), primary_key=True)


class DocumentChunk(UuidPrimaryKey, CreatedAt, Searchable, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("uq_document_chunks_document_position", "document_id", "position", unique=True),
        Index("ix_document_chunks_words", "words", postgresql_using="gin"),
    )

    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int]
    page: Mapped[int | None] = mapped_column(SmallInteger)
    section: Mapped[str | None] = mapped_column(String(200))

    document: Mapped[Document] = relationship()


class AgentMemory(UuidPrimaryKey, CreatedAt, Searchable, Base):
    """Algo que vale lembrar. Só chega a um agente depois que uma pessoa aprova.

    Corrigir cria outra linha: quem consultou a anterior continua apontando para ela.
    """

    __tablename__ = "agent_memories"
    __table_args__ = (
        CheckConstraint("scope IN ('agent', 'department', 'company')", name="scope"),
        CheckConstraint("kind IN ('preference', 'learning', 'decision', 'fact')", name="kind"),
        CheckConstraint(
            "status IN ('proposed', 'active', 'rejected', 'superseded', 'deleted')", name="status"
        ),
        CheckConstraint(
            "(scope = 'agent') = (agent_id IS NOT NULL) "
            "AND (scope = 'department') = (department_id IS NOT NULL)",
            name="scope_target",
        ),
        CheckConstraint("status <> 'active' OR decided_by IS NOT NULL", name="approved"),
        Index("ix_agent_memories_org_status", "organization_id", "status"),
        Index("ix_agent_memories_words", "words", postgresql_using="gin"),
    )

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    scope: Mapped[MemoryScope] = mapped_column(String(20))
    agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id"))
    department_id: Mapped[UUID | None] = mapped_column(ForeignKey("departments.id"))
    kind: Mapped[MemoryKind] = mapped_column(String(20))
    status: Mapped[MemoryStatus] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(500))
    # Quem sugeriu. Sem agente, a pessoa escreveu a memória diretamente.
    proposed_by: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id"))
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    mission_id: Mapped[UUID | None] = mapped_column(ForeignKey("missions.id"))
    replaces_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_memories.id"))
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    agent: Mapped[Agent | None] = relationship(foreign_keys=[agent_id])
    department: Mapped[Department | None] = relationship()
    proposer: Mapped[Agent | None] = relationship(foreign_keys=[proposed_by])
    decider: Mapped[User | None] = relationship()
