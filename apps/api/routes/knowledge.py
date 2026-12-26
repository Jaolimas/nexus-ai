from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime, BaseModel, Field, ValidationError, field_validator
from starlette.datastructures import UploadFile

from apps.api.dependencies.core import AgentsDep, DbDep, KnowledgeDep, require_permission
from apps.api.routes.organization import AgentRef
from backend.core.errors import InvalidRequest
from backend.identity.models import UserSession
from backend.identity.rbac import KNOWLEDGE_MANAGE, KNOWLEDGE_READ
from backend.knowledge.access import person
from backend.knowledge.extraction import MAX_BYTES
from backend.knowledge.models import (
    AgentMemory,
    Classification,
    Document,
    DocumentChunk,
    MemoryKind,
    MemoryScope,
    MemoryStatus,
)
from backend.knowledge.service import MAX_MEMORY
from backend.organization.service import get_agent

router = APIRouter(tags=["knowledge"])

ReaderDep = Annotated[UserSession, Depends(require_permission(KNOWLEDGE_READ))]
ManagerDep = Annotated[UserSession, Depends(require_permission(KNOWLEDGE_MANAGE))]

# Folga para os outros campos do formulário.
_MAX_REQUEST = MAX_BYTES + 64 * 1024


def _clean(value: str) -> str:
    return " ".join(value.replace("\x00", "").split())


class DocumentFields(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=300)
    classification: Classification
    departments: list[str] = Field(default=[], max_length=50)
    expires_at: AwareDatetime | None = None

    _strip = field_validator("title", "source", mode="before")(_clean)


class DocumentCreated(BaseModel):
    id: UUID
    masked: int


class DocumentItem(BaseModel):
    id: UUID
    title: str
    source: str
    file_name: str
    media_type: str
    classification: Classification
    departments: list[str]
    masked: int
    uploaded_by: str
    created_at: datetime
    expires_at: datetime | None

    @classmethod
    def fields(cls, document: Document) -> dict[str, object]:
        same = ("id", "title", "source", "file_name", "media_type", "classification", "masked")
        return {
            **{name: getattr(document, name) for name in same},
            "created_at": document.created_at,
            "expires_at": document.expires_at,
            "departments": [item.code for item in document.departments],
            "uploaded_by": document.uploader.display_name,
        }


class DocumentRow(DocumentItem):
    chunks: int
    # Trechos já prontos para a busca por significado.
    indexed: int


class SearchModel(BaseModel):
    name: str
    available: bool
    pending: int


class Library(BaseModel):
    can_manage: bool
    model: SearchModel
    documents: list[DocumentRow]


class Passage(BaseModel):
    position: int
    page: int | None
    section: str | None
    content: str

    @classmethod
    def build(cls, chunk: DocumentChunk) -> Self:
        return cls(
            position=chunk.position,
            page=chunk.page,
            section=chunk.section,
            content=chunk.content,
        )


class DocumentDetail(DocumentItem):
    passages: list[Passage]


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)

    _strip = field_validator("query", mode="before")(_clean)


class Hit(BaseModel):
    document_id: UUID
    title: str
    source: str
    classification: Classification
    passage: Passage


class Memory(BaseModel):
    id: UUID
    scope: MemoryScope
    agent: AgentRef | None
    department: str | None
    kind: MemoryKind
    status: MemoryStatus
    content: str
    reason: str
    proposed_by: AgentRef | None
    run_id: UUID | None
    mission_id: UUID | None
    corrected: bool
    decided_by: str | None
    decided_at: datetime | None
    created_at: datetime
    expires_at: datetime | None

    @classmethod
    def build(cls, item: AgentMemory) -> Self:
        same = (
            "id",
            "scope",
            "kind",
            "status",
            "content",
            "reason",
            "run_id",
            "mission_id",
            "decided_at",
            "created_at",
            "expires_at",
        )
        return cls(
            **{name: getattr(item, name) for name in same},
            agent=AgentRef.from_agent(item.agent) if item.agent else None,
            department=item.department.name if item.department else None,
            proposed_by=AgentRef.from_agent(item.proposer) if item.proposer else None,
            corrected=item.replaces_id is not None,
            decided_by=item.decider.display_name if item.decider else None,
        )


class MemoryCenter(BaseModel):
    can_manage: bool
    items: list[Memory]


class MemoryFields(BaseModel):
    content: str = Field(min_length=10, max_length=MAX_MEMORY)
    kind: MemoryKind
    scope: MemoryScope
    # Código do agente ou do departamento.
    target: str | None = Field(default=None, max_length=30)
    reason: str = Field(min_length=3, max_length=500)
    expires_at: AwareDatetime | None = None

    _strip = field_validator("content", "reason", mode="before")(_clean)


class MemoryDecision(BaseModel):
    approve: bool


class MemoryCreated(BaseModel):
    id: UUID


@router.get("/documents")
def read_documents(db: DbDep, session: ReaderDep, knowledge: KnowledgeDep) -> Library:
    reader = person(session.user)
    state = knowledge.index_status(db, session.user.organization_id)
    return Library(
        can_manage=reader.can_manage,
        model=SearchModel(name=state.model, available=state.available, pending=state.pending),
        documents=[
            DocumentRow.model_validate(
                {
                    **DocumentItem.fields(row.document),
                    "chunks": row.chunks,
                    "indexed": row.indexed,
                }
            )
            for row in knowledge.list_documents(db, reader)
        ],
    )


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def add_document(
    request: Request, db: DbDep, session: ManagerDep, knowledge: KnowledgeDep
) -> DocumentCreated:
    """O corpo só é lido depois de conferir a permissão e o tamanho."""
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > _MAX_REQUEST:
        raise InvalidRequest(f"Envie um arquivo de até {MAX_BYTES // 1024**2} MB.")
    async with request.form(max_files=1, max_fields=10) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile) or not file.filename:
            raise InvalidRequest("Escolha um arquivo.")
        try:
            fields = DocumentFields.model_validate(
                {
                    **{key: value for key, value in form.items() if key != "file" and value},
                    "departments": [str(code) for code in form.getlist("departments") if code],
                }
            )
        except ValidationError as error:
            raise RequestValidationError(error.errors()) from error
        name, data = file.filename, await file.read()
    document = await run_in_threadpool(
        lambda: knowledge.add_document(
            db, session.user, file_name=name, data=data, **fields.model_dump()
        )
    )
    return DocumentCreated(id=document.id, masked=document.masked)


@router.get("/documents/{document_id}")
def read_document(
    document_id: UUID, db: DbDep, session: ReaderDep, knowledge: KnowledgeDep
) -> DocumentDetail:
    document = knowledge.get_document(db, person(session.user), document_id)
    return DocumentDetail.model_validate(
        {
            **DocumentItem.fields(document),
            "passages": [Passage.build(chunk) for chunk in knowledge.chunks(db, document.id)],
        }
    )


@router.put("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_document(
    document_id: UUID,
    body: DocumentFields,
    db: DbDep,
    session: ManagerDep,
    knowledge: KnowledgeDep,
) -> None:
    knowledge.update_document(db, session.user, document_id, **body.model_dump())


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID, db: DbDep, session: ManagerDep, knowledge: KnowledgeDep
) -> None:
    knowledge.delete_document(db, session.user, document_id)


@router.post("/documents/search")
def search_documents(
    body: SearchRequest, db: DbDep, session: ReaderDep, knowledge: KnowledgeDep
) -> list[Hit]:
    """Por POST: o que alguém pesquisa não deve ficar em endereços nem em logs."""
    return [
        Hit(
            document_id=chunk.document_id,
            title=chunk.document.title,
            source=chunk.document.source,
            classification=chunk.document.classification,
            passage=Passage.build(chunk),
        )
        for chunk in knowledge.search(db, person(session.user), body.query, 8)
    ]


@router.get("/memories")
def read_memories(
    db: DbDep,
    session: ReaderDep,
    knowledge: KnowledgeDep,
    agent: Annotated[str | None, Query(max_length=30)] = None,
) -> MemoryCenter:
    """Quem não administra vê só o que já vale para a empresa toda."""
    user = session.user
    agent_id = get_agent(db, user.organization_id, agent).id if agent else None
    manages = person(user).can_manage
    return MemoryCenter(
        can_manage=manages,
        items=[
            Memory.build(item)
            for item in knowledge.list_memories(db, user.organization_id, agent_id=agent_id)
            if manages or (item.status == "active" and item.scope == "company")
        ],
    )


@router.post("/memories", status_code=status.HTTP_201_CREATED)
def add_memory(
    body: MemoryFields,
    db: DbDep,
    session: ManagerDep,
    knowledge: KnowledgeDep,
    agents: AgentsDep,
) -> MemoryCreated:
    _check_target(body, agents)
    return MemoryCreated(id=knowledge.remember(db, session.user, **body.model_dump()).id)


@router.put("/memories/{memory_id}")
def correct_memory(
    memory_id: UUID,
    body: MemoryFields,
    db: DbDep,
    session: ManagerDep,
    knowledge: KnowledgeDep,
    agents: AgentsDep,
) -> MemoryCreated:
    """Corrigir cria outra memória e aposenta a anterior."""
    _check_target(body, agents)
    memory = knowledge.remember(db, session.user, **body.model_dump(), replaces=memory_id)
    return MemoryCreated(id=memory.id)


@router.post("/memories/{memory_id}/decision", status_code=status.HTTP_204_NO_CONTENT)
def decide_memory(
    memory_id: UUID,
    body: MemoryDecision,
    db: DbDep,
    session: ManagerDep,
    knowledge: KnowledgeDep,
) -> None:
    knowledge.decide_memory(db, session.user, memory_id, body.approve)


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def forget_memory(memory_id: UUID, db: DbDep, session: ManagerDep, knowledge: KnowledgeDep) -> None:
    knowledge.forget(db, session.user, memory_id)


def _check_target(body: MemoryFields, agents: AgentsDep) -> None:
    if body.scope == "agent" and agents.definition(body.target or "") is None:
        raise InvalidRequest("Escolha um agente que já tenha instruções e ferramentas.")
