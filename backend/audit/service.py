import base64
import binascii
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import or_, select, tuple_
from sqlalchemy.orm import Session

from backend.audit.models import AuditLog, SecurityEvent
from backend.core.context import correlation_id
from backend.core.errors import InvalidRequest
from backend.core.logging import redact


def record_audit(
    db: Session,
    *,
    organization_id: UUID,
    actor_type: Literal["user", "agent", "system"],
    event_type: str,
    actor_id: UUID | None = None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Adiciona o evento à transação atual: a ação e seu registro valem juntos ou nenhum."""
    db.add(
        AuditLog(
            organization_id=organization_id,
            actor_type=actor_type,
            actor_id=actor_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            details=redact(details or {}),
            correlation_id=correlation_id.get(),
        )
    )


def record_security_event(
    db: Session,
    *,
    event_type: str,
    severity: Literal["info", "warning", "critical"],
    organization_id: UUID | None = None,
    user_id: UUID | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        SecurityEvent(
            organization_id=organization_id,
            user_id=user_id,
            event_type=event_type,
            severity=severity,
            ip_address=ip_address,
            details=redact(details or {}),
            correlation_id=correlation_id.get(),
        )
    )


def list_audit(
    db: Session,
    *,
    organization_id: UUID,
    limit: int,
    cursor: str | None = None,
    event_type: str | None = None,
    actor_type: str | None = None,
    entity_type: str | None = None,
    correlation: UUID | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> tuple[Sequence[AuditLog], str | None]:
    query = (
        select(AuditLog)
        .where(AuditLog.organization_id == organization_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit + 1)
    )
    for column, value in (
        (AuditLog.event_type, event_type),
        (AuditLog.actor_type, actor_type),
        (AuditLog.entity_type, entity_type),
    ):
        if value:
            query = query.where(column == value)
    if correlation:
        # O pedido de uma pessoa tem o próprio id; a missão aparece nele como entidade.
        entities = select(AuditLog.entity_id).where(
            AuditLog.organization_id == organization_id,
            AuditLog.correlation_id == correlation,
            AuditLog.entity_id.is_not(None),
        )
        query = query.where(
            or_(AuditLog.correlation_id == correlation, AuditLog.entity_id.in_(entities))
        )
    if since:
        query = query.where(AuditLog.created_at >= since)
    if until:
        query = query.where(AuditLog.created_at < until)
    if cursor:
        query = query.where(tuple_(AuditLog.created_at, AuditLog.id) < _decode_cursor(cursor))
    rows = db.scalars(query).all()
    page = rows[:limit]
    return page, _encode_cursor(page[-1]) if len(rows) > limit else None


def _encode_cursor(row: AuditLog) -> str:
    return base64.urlsafe_b64encode(f"{row.created_at.isoformat()}|{row.id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        created_at, row_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        moment = datetime.fromisoformat(created_at)
        if moment.tzinfo is None:
            raise ValueError("cursor sem fuso horário")
        return moment, UUID(row_id)
    except (ValueError, binascii.Error) as error:
        raise InvalidRequest("O cursor de paginação é inválido.") from error
