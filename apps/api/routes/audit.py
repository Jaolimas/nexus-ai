from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.dependencies.core import DbDep, MissionsDep, require_permission
from backend.audit.models import AuditLog
from backend.audit.service import list_audit
from backend.identity.models import User, UserSession
from backend.identity.rbac import AUDIT_READ
from backend.organization.models import Agent

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_type: str
    actor_id: UUID | None
    event_type: str
    entity_type: str | None
    entity_id: UUID | None
    details: dict[str, Any]
    correlation_id: UUID | None
    created_at: datetime
    actor_name: str | None = None


class AuditPage(BaseModel):
    items: list[AuditEntry]
    next_cursor: str | None


@router.get("")
def read_audit(
    db: DbDep,
    session: Annotated[UserSession, Depends(require_permission(AUDIT_READ))],
    missions: MissionsDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    event_type: Annotated[str | None, Query(max_length=100)] = None,
    actor_type: Literal["user", "agent", "system"] | None = None,
    entity_type: Annotated[str | None, Query(max_length=100)] = None,
    mission_id: UUID | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
) -> AuditPage:
    organization_id = session.user.organization_id
    mission = missions.get(db, organization_id, mission_id) if mission_id else None
    rows, next_cursor = list_audit(
        db,
        organization_id=organization_id,
        limit=limit,
        cursor=cursor,
        event_type=event_type,
        actor_type=actor_type,
        entity_type=entity_type,
        correlation=mission.correlation_id if mission else None,
        since=since,
        until=until,
    )
    return AuditPage(items=entries(db, rows), next_cursor=next_cursor)


def entries(db: Session, rows: Sequence[AuditLog]) -> list[AuditEntry]:
    """Os registros com o nome atual de quem agiu."""
    ids = {row.actor_id for row in rows if row.actor_id}
    names: dict[UUID, str] = {}
    for query in (
        select(User.id, User.display_name).where(User.id.in_(ids)),
        select(Agent.id, Agent.name).where(Agent.id.in_(ids)),
    ):
        names.update({row_id: name for row_id, name in db.execute(query)})
    return [
        AuditEntry.model_validate(row).model_copy(
            update={"actor_name": names.get(row.actor_id) if row.actor_id else None}
        )
        for row in rows
    ]
