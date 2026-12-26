"""Casos de uso da base de documentos e da memória."""

import hashlib
import logging
import threading
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, contains_eager, joinedload, selectinload, sessionmaker

from backend.audit.service import record_audit
from backend.core.errors import Conflict, InvalidRequest, NotFound
from backend.identity.models import User
from backend.knowledge.access import Reader, person, readable_documents, readable_memories
from backend.knowledge.embeddings import Embedder
from backend.knowledge.extraction import extract, mask
from backend.knowledge.models import (
    AgentMemory,
    Classification,
    Document,
    DocumentChunk,
    DocumentDepartment,
    MemoryKind,
    MemoryScope,
)
from backend.knowledge.search import ranked
from backend.organization.models import Agent, Department

logger = logging.getLogger(__name__)

MAX_MEMORY = 600
_BATCH = 16
# Depois de vencer, o conteúdo ainda pode ser renovado por este tempo. Aí é apagado.
_RETENTION = timedelta(days=30)


@dataclass(frozen=True)
class DocumentSummary:
    document: Document
    chunks: int
    indexed: int


@dataclass(frozen=True)
class IndexStatus:
    model: str
    available: bool
    pending: int


class KnowledgeService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        embedder: Embedder,
        *,
        indexes: bool = True,
    ) -> None:
        self._sessions = session_factory
        self._indexes = indexes
        self._embedder = embedder
        self._indexing = threading.Lock()
        self._stopping = threading.Event()

    # Documentos

    def add_document(
        self,
        db: Session,
        user: User,
        *,
        file_name: str,
        data: bytes,
        title: str,
        source: str,
        classification: Classification,
        departments: Collection[str],
        expires_at: datetime | None,
    ) -> Document:
        extracted = extract(file_name, data)
        document = Document(
            id=uuid4(),
            organization_id=user.organization_id,
            uploaded_by=user.id,
            title=title,
            source=source,
            file_name=file_name[-255:],
            media_type=extracted.media_type,
            content_hash=hashlib.sha256(data).hexdigest(),
            classification=classification,
            masked=extracted.masked,
            expires_at=_future(expires_at),
            departments=self._departments(db, user.organization_id, classification, departments),
        )
        db.add(document)
        try:
            db.flush()
        except IntegrityError as error:
            db.rollback()
            raise Conflict("Este arquivo já está na base de documentos.") from error
        db.add_all(
            DocumentChunk(
                document_id=document.id,
                position=position,
                page=chunk.page,
                section=chunk.section,
                content=chunk.content,
            )
            for position, chunk in enumerate(extracted.chunks, start=1)
        )
        self._audit(
            db,
            user,
            "document.added",
            document.id,
            {
                "title": _public_title(document),
                "classification": classification,
                "departments": sorted(departments),
                "chunks": len(extracted.chunks),
                "masked": extracted.masked,
            },
        )
        db.commit()
        self.index_soon()
        return document

    def update_document(
        self,
        db: Session,
        user: User,
        document_id: UUID,
        *,
        title: str,
        source: str,
        classification: Classification,
        departments: Collection[str],
        expires_at: datetime | None,
    ) -> None:
        document = self.get_document(db, person(user), document_id)
        before = document.classification
        document.title = title
        document.source = source
        document.classification = classification
        document.departments = self._departments(
            db, user.organization_id, classification, departments
        )
        if expires_at != document.expires_at:
            document.expires_at = _future(expires_at)
        self._audit(
            db,
            user,
            "document.updated",
            document.id,
            {
                "title": _public_title(document),
                "before": before,
                "classification": classification,
                "departments": sorted(departments),
                "expires_at": expires_at.isoformat() if expires_at else None,
            },
        )
        db.commit()

    def delete_document(self, db: Session, user: User, document_id: UUID) -> None:
        document = self.get_document(db, person(user), document_id)
        self._erase(db, document)
        self._audit(db, user, "document.deleted", document.id, {"title": _public_title(document)})
        db.commit()

    def get_document(self, db: Session, reader: Reader, document_id: UUID) -> Document:
        document = db.scalar(
            select(Document)
            .where(Document.id == document_id, readable_documents(reader))
            .options(selectinload(Document.departments), joinedload(Document.uploader))
        )
        if document is None:
            # A mesma resposta para "não existe" e "não pode ler": não confirma que ele existe.
            raise NotFound("Este documento não existe ou não está ao seu alcance.")
        return document

    def list_documents(self, db: Session, reader: Reader) -> Sequence[DocumentSummary]:
        rows = db.execute(
            select(Document, *self._counts())
            .outerjoin(DocumentChunk, DocumentChunk.document_id == Document.id)
            .where(readable_documents(reader))
            .group_by(Document.id)
            .order_by(Document.created_at.desc())
            .limit(500)
            .options(selectinload(Document.departments), selectinload(Document.uploader))
        )
        return [DocumentSummary(*row) for row in rows]

    def reaches_all(self, db: Session, reader: Reader, ids: Collection[UUID]) -> bool:
        found = db.scalars(
            select(Document.id).where(Document.id.in_(ids), readable_documents(reader))
        )
        return set(found) >= set(ids)

    def chunks(
        self, db: Session, document_id: UUID, after: int = 0, limit: int = 1000
    ) -> Sequence[DocumentChunk]:
        """Trechos de um documento que quem chama já pôde ler com `get_document`."""
        return db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id, DocumentChunk.position > after)
            .order_by(DocumentChunk.position)
            .limit(limit)
        ).all()

    def search(
        self, db: Session, reader: Reader, query: str, limit: int = 5
    ) -> Sequence[DocumentChunk]:
        allowed = DocumentChunk.document_id.in_(
            select(Document.id).where(readable_documents(reader))
        )
        ids = ranked(db, self._embedder, DocumentChunk, allowed, query, limit)
        # A permissão é conferida outra vez na leitura do texto.
        found = db.scalars(
            select(DocumentChunk)
            .join(DocumentChunk.document)
            .where(DocumentChunk.id.in_(ids), readable_documents(reader))
            .options(contains_eager(DocumentChunk.document))
        ).all()
        return sorted(found, key=lambda chunk: ids.index(chunk.id))

    # Memória

    def remember(
        self,
        db: Session,
        user: User,
        *,
        content: str,
        kind: MemoryKind,
        scope: MemoryScope,
        target: str | None,
        reason: str,
        expires_at: datetime | None,
        replaces: UUID | None = None,
    ) -> AgentMemory:
        """Uma pessoa escreve ou corrige uma memória. Vale na hora: ela já é a aprovação."""
        agent_id, department_id = self._target(db, user.organization_id, scope, target)
        memory = AgentMemory(
            id=uuid4(),
            organization_id=user.organization_id,
            scope=scope,
            agent_id=agent_id,
            department_id=department_id,
            kind=kind,
            status="active",
            content=mask(content)[0],
            reason=reason,
            decided_by=user.id,
            decided_at=datetime.now(UTC),
            expires_at=_future(expires_at),
        )
        if replaces:
            old = self._memory(db, user.organization_id, replaces)
            if old.status not in ("active", "proposed"):
                raise Conflict("Esta memória não pode mais ser corrigida.")
            old.status = "superseded"
            memory.replaces_id = old.id
            memory.proposed_by = old.proposed_by
            memory.run_id = old.run_id
            memory.mission_id = old.mission_id
        db.add(memory)
        event = "memory.corrected" if replaces else "memory.added"
        self._audit(db, user, event, memory.id, {"scope": scope, "kind": kind}, "agent_memory")
        db.commit()
        self.index_soon()
        return memory

    def suggest(
        self,
        db: Session,
        agent: Agent,
        *,
        content: str,
        kind: MemoryKind,
        scope: MemoryScope,
        reason: str,
        run_id: UUID,
        mission_id: UUID | None,
    ) -> UUID:
        """Um agente propõe. Nada muda para ninguém até uma pessoa aprovar."""
        content = mask(content)[0]
        same = db.scalar(
            select(AgentMemory.id)
            .where(
                AgentMemory.organization_id == agent.organization_id,
                AgentMemory.status.in_(("proposed", "active")),
                func.lower(AgentMemory.content) == content.lower(),
            )
            .limit(1)
        )
        if same:
            raise Conflict("Isto já está na memória ou espera validação.")
        memory = AgentMemory(
            id=uuid4(),
            organization_id=agent.organization_id,
            scope=scope,
            agent_id=agent.id if scope == "agent" else None,
            department_id=agent.department_id if scope == "department" else None,
            kind=kind,
            status="proposed",
            content=content,
            reason=reason,
            proposed_by=agent.id,
            run_id=run_id,
            mission_id=mission_id,
        )
        db.add(memory)
        record_audit(
            db,
            organization_id=agent.organization_id,
            actor_type="agent",
            actor_id=agent.id,
            event_type="memory.proposed",
            entity_type="agent_memory",
            entity_id=memory.id,
            details={"scope": scope, "kind": kind, "run_id": str(run_id)},
        )
        db.commit()
        return memory.id

    def suggestions(self, db: Session, run_id: UUID) -> int:
        query = select(func.count()).select_from(AgentMemory).where(AgentMemory.run_id == run_id)
        return db.scalar(query) or 0

    def decide_memory(self, db: Session, user: User, memory_id: UUID, approve: bool) -> AgentMemory:
        memory = self._memory(db, user.organization_id, memory_id)
        if memory.status != "proposed":
            raise Conflict("Esta sugestão já foi decidida.")
        memory.status = "active" if approve else "rejected"
        memory.decided_by = user.id
        memory.decided_at = datetime.now(UTC)
        event = "memory.approved" if approve else "memory.rejected"
        self._audit(db, user, event, memory.id, {}, "agent_memory")
        db.commit()
        if approve:
            self.index_soon()
        return memory

    def forget(self, db: Session, user: User, memory_id: UUID) -> None:
        memory = self._memory(db, user.organization_id, memory_id)
        if memory.status == "deleted":
            return
        self._erase_memory(memory)
        self._audit(db, user, "memory.deleted", memory.id, {}, "agent_memory")
        db.commit()

    def list_memories(
        self, db: Session, organization_id: UUID, *, agent_id: UUID | None = None
    ) -> Sequence[AgentMemory]:
        conditions: list[ColumnElement[bool]] = [
            AgentMemory.organization_id == organization_id,
            AgentMemory.status.in_(("proposed", "active")),
        ]
        if agent_id:
            conditions.append(
                or_(AgentMemory.agent_id == agent_id, AgentMemory.proposed_by == agent_id)
            )
        return db.scalars(
            select(AgentMemory)
            .where(*conditions)
            .order_by(AgentMemory.created_at.desc())
            .limit(500)
            .options(
                joinedload(AgentMemory.agent),
                joinedload(AgentMemory.department),
                joinedload(AgentMemory.proposer),
                joinedload(AgentMemory.decider),
            )
        ).all()

    def recall(
        self, db: Session, reader: Reader, request: str, limit: int = 6
    ) -> Sequence[AgentMemory]:
        """O que lembrar neste pedido: preferências primeiro, depois o que combina com ele."""
        allowed = readable_memories(reader)
        preferences = db.scalars(
            select(AgentMemory)
            .where(allowed, AgentMemory.kind == "preference")
            .order_by(AgentMemory.created_at.desc())
            .limit(limit)
        ).all()
        ids = ranked(
            db,
            self._embedder,
            AgentMemory,
            allowed & (AgentMemory.kind != "preference"),
            request,
            limit,
        )
        related = db.scalars(select(AgentMemory).where(AgentMemory.id.in_(ids), allowed)).all()
        return [*preferences, *sorted(related, key=lambda memory: ids.index(memory.id))]

    def memories(self, db: Session, organization_id: UUID, ids: Collection[UUID]) -> dict[str, str]:
        """O texto atual de cada memória usada. Uma memória apagada some também do histórico."""
        rows = db.execute(
            select(AgentMemory.id, AgentMemory.content).where(
                AgentMemory.organization_id == organization_id,
                AgentMemory.id.in_(ids),
                AgentMemory.status != "deleted",
            )
        )
        return {str(row_id): content for row_id, content in rows}

    # Índice e retenção

    def index_status(self, db: Session, organization_id: UUID) -> IndexStatus:
        pending = db.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .join(DocumentChunk.document)
            .where(Document.organization_id == organization_id, self._outdated(DocumentChunk))
        )
        return IndexStatus(self._embedder.name, self._embedder.available(), pending or 0)

    def index_soon(self) -> None:
        """Calcula os vetores que faltam em segundo plano. A busca por palavras já funciona."""
        if self._indexes and self._embedder.available() and not self._stopping.is_set():
            threading.Thread(target=self.index_pending, daemon=True, name="embeddings").start()

    def index_pending(self) -> int:
        if not self._indexing.acquire(blocking=False):
            return 0
        done = 0
        try:
            while not self._stopping.is_set():
                count = self._index_batch(DocumentChunk) + self._index_batch(AgentMemory)
                if not count:
                    break
                done += count
        except Exception:
            logger.exception("indexing_failed")
        finally:
            self._indexing.release()
        return done

    def maintain(self, db: Session) -> None:
        """Apaga o que venceu há mais de 30 dias e retoma a indexação que ficou pela metade."""
        limit = datetime.now(UTC) - _RETENTION
        documents = db.scalars(
            select(Document).where(Document.status == "active", Document.expires_at < limit)
        ).all()
        memories = db.scalars(
            select(AgentMemory).where(
                AgentMemory.status != "deleted", AgentMemory.expires_at < limit
            )
        ).all()
        for document in documents:
            self._erase(db, document)
            self._expired(db, document.organization_id, "document", document.id)
        for memory in memories:
            self._erase_memory(memory)
            self._expired(db, memory.organization_id, "memory", memory.id)
        db.commit()
        self.index_soon()

    def shutdown(self) -> None:
        self._stopping.set()

    # Apoio

    def _index_batch(self, model: type[DocumentChunk] | type[AgentMemory]) -> int:
        with self._sessions() as db:
            query = select(model.id, model.content).where(self._outdated(model))
            if model is AgentMemory:
                query = query.where(AgentMemory.status == "active")
            rows = db.execute(query.limit(_BATCH)).all()
        for row_id, content in rows:
            vector = self._embedder.passage(content)
            with self._sessions() as db:
                # Se o texto foi apagado enquanto o vetor era calculado, nada é gravado.
                db.execute(
                    update(model)
                    .where(model.id == row_id, model.content == content)
                    .values(embedding=vector, embedding_model=self._embedder.name)
                )
                db.commit()
        return len(rows)

    def _outdated(self, model: type[DocumentChunk] | type[AgentMemory]) -> ColumnElement[bool]:
        return model.embedding_model.is_distinct_from(self._embedder.name)

    def _counts(self) -> tuple[ColumnElement[int], ColumnElement[int]]:
        current = DocumentChunk.embedding_model == self._embedder.name
        return func.count(DocumentChunk.id), func.count(DocumentChunk.id).filter(current)

    def _departments(
        self,
        db: Session,
        organization_id: UUID,
        classification: Classification,
        codes: Collection[str],
    ) -> list[Department]:
        if classification != "confidential":
            return []
        if not codes:
            raise InvalidRequest("Escolha quais departamentos podem ler o documento confidencial.")
        found = db.scalars(
            select(Department).where(
                Department.organization_id == organization_id, Department.code.in_(codes)
            )
        ).all()
        if len(found) != len(set(codes)):
            raise InvalidRequest("Um dos departamentos não existe.")
        return list(found)

    def _target(
        self, db: Session, organization_id: UUID, scope: MemoryScope, code: str | None
    ) -> tuple[UUID | None, UUID | None]:
        if scope == "company":
            return None, None
        column = Agent.employee_code if scope == "agent" else Department.code
        model = Agent if scope == "agent" else Department
        found = db.scalar(
            select(model.id).where(
                model.organization_id == organization_id, column == (code or "").upper()
            )
        )
        if found is None:
            raise InvalidRequest("Escolha a quem esta memória pertence.")
        return (found, None) if scope == "agent" else (None, found)

    def _memory(self, db: Session, organization_id: UUID, memory_id: UUID) -> AgentMemory:
        memory = db.scalar(
            select(AgentMemory)
            .where(AgentMemory.id == memory_id, AgentMemory.organization_id == organization_id)
            .with_for_update()
        )
        if memory is None:
            raise NotFound("Esta memória não existe.")
        return memory

    @staticmethod
    def _erase(db: Session, document: Document) -> None:
        """Remove texto e vetores. Fica só o registro de que o documento existiu."""
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        db.execute(delete(DocumentDepartment).where(DocumentDepartment.document_id == document.id))
        document.status = "deleted"
        document.deleted_at = datetime.now(UTC)

    @staticmethod
    def _erase_memory(memory: AgentMemory) -> None:
        memory.status = "deleted"
        memory.content = ""
        memory.reason = ""
        memory.embedding = None
        memory.embedding_model = None

    def _expired(self, db: Session, organization_id: UUID, kind: str, entity_id: UUID) -> None:
        record_audit(
            db,
            organization_id=organization_id,
            actor_type="system",
            event_type=f"{kind}.expired",
            entity_type="document" if kind == "document" else "agent_memory",
            entity_id=entity_id,
        )

    def _audit(
        self,
        db: Session,
        user: User,
        event: str,
        entity_id: UUID,
        details: dict[str, Any],
        entity_type: str = "document",
    ) -> None:
        record_audit(
            db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=user.id,
            event_type=event,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )


def _public_title(document: Document) -> str | None:
    """A auditoria não pode ser apagada e tem outros leitores: o título reservado fica fora."""
    return document.title if document.classification == "internal" else None


def _future(value: datetime | None) -> datetime | None:
    if value and value <= datetime.now(UTC):
        raise InvalidRequest("A validade precisa ser uma data futura.")
    return value
