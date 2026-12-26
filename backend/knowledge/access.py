"""Quem pode ler o quê. Toda busca parte destas condições, antes de comparar qualquer texto."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import ColumnElement, and_, false, or_, select
from sqlalchemy.orm import Session

from backend.core.errors import PermissionDenied
from backend.identity.models import User
from backend.identity.rbac import KNOWLEDGE_MANAGE, KNOWLEDGE_READ
from backend.knowledge.models import AgentMemory, Document, DocumentDepartment
from backend.organization.models import Agent, Department


@dataclass(frozen=True)
class Reader:
    organization_id: UUID
    # Vazio quando quem lê é uma pessoa.
    agent_id: UUID | None = None
    departments: frozenset[UUID] = frozenset()
    can_read: bool = False
    # A pessoa que lê, ou que pediu a tarefa ao agente, alcança documentos reservados.
    can_manage: bool = False


def person(user: User) -> Reader:
    codes = user.permission_codes
    return Reader(
        user.organization_id,
        can_read=KNOWLEDGE_READ in codes,
        can_manage=KNOWLEDGE_MANAGE in codes,
    )


def agent_reader(db: Session, agent: Agent, requester_permissions: Collection[str]) -> Reader:
    """O agente lê pelo seu departamento e pelos que lidera, sem passar de quem fez o pedido."""
    led = db.scalars(select(Department.id).where(Department.lead_id == agent.id))
    return Reader(
        agent.organization_id,
        agent.id,
        frozenset({agent.department_id, *led}),
        can_read=KNOWLEDGE_READ in requester_permissions,
        can_manage=KNOWLEDGE_MANAGE in requester_permissions,
    )


def require_confidential(user: User, confidential: bool) -> None:
    """O resultado de um agente tem o mesmo alcance dos documentos que ele leu."""
    if confidential and KNOWLEDGE_MANAGE not in user.permission_codes:
        raise PermissionDenied("Isto usou documentos confidenciais, que o seu papel não alcança.")


def readable_documents(reader: Reader) -> ColumnElement[bool]:
    """Documentos ativos que `reader` pode ler. Vencidos só aparecem para quem administra."""
    if not reader.can_read:
        return false()
    base = and_(Document.organization_id == reader.organization_id, Document.status == "active")
    current = or_(Document.expires_at.is_(None), Document.expires_at > datetime.now(UTC))
    if reader.agent_id is None:
        if reader.can_manage:
            return base
        return and_(base, current, Document.classification == "internal")
    visible = Document.classification == "internal"
    if reader.can_manage and reader.departments:
        shared = select(DocumentDepartment.document_id).where(
            DocumentDepartment.department_id.in_(reader.departments)
        )
        visible = or_(
            visible, and_(Document.classification == "confidential", Document.id.in_(shared))
        )
    # `restricted` nunca chega a um agente.
    return and_(base, current, visible)


def readable_memories(reader: Reader) -> ColumnElement[bool]:
    """Memórias aprovadas e em vigor que o agente pode usar."""
    if not reader.can_read or reader.agent_id is None:
        return false()
    return and_(
        AgentMemory.organization_id == reader.organization_id,
        AgentMemory.status == "active",
        or_(AgentMemory.expires_at.is_(None), AgentMemory.expires_at > datetime.now(UTC)),
        or_(
            AgentMemory.scope == "company",
            AgentMemory.agent_id == reader.agent_id,
            AgentMemory.department_id.in_(reader.departments),
        ),
    )
