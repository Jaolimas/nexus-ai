from datetime import UTC, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel

from apps.api.dependencies.core import ApprovalsDep, DbDep, MissionsDep
from apps.api.routes.audit import AuditEntry, entries
from apps.api.routes.missions import MissionSummary, summarize
from apps.api.routes.organization import DepartmentSummary, ReaderDep
from apps.api.routes.system import Component
from backend.audit.service import list_audit
from backend.identity.rbac import AGENTS_RUN, APPROVALS_READ, AUDIT_READ, SYSTEM_READ
from backend.organization.service import list_departments
from backend.system.health import check_components

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class Dashboard(BaseModel):
    """Só contém o que o sistema mede hoje. `null` significa sem permissão para ver."""

    generated_at: datetime
    departments: list[DepartmentSummary]
    missions: list[MissionSummary] | None
    pending_approvals: int | None
    components: list[Component] | None
    recent_activity: list[AuditEntry] | None


@router.get("")
def read_dashboard(
    request: Request,
    db: DbDep,
    session: ReaderDep,
    missions: MissionsDep,
    approvals: ApprovalsDep,
) -> Dashboard:
    organization_id = session.user.organization_id
    permissions = session.user.permission_codes
    departments = [
        DepartmentSummary.from_department(row) for row in list_departments(db, organization_id)
    ]
    recent = None
    if AGENTS_RUN in permissions:
        recent = summarize(db, missions, missions.list_missions(db, organization_id, 3))
    activity = None
    if AUDIT_READ in permissions:
        rows, _ = list_audit(db, organization_id=organization_id, limit=8)
        activity = entries(db, rows)
    components = None
    if SYSTEM_READ in permissions:
        state = request.app.state
        checks = check_components(
            state.engine,
            state.redis,
            redis_emulated=state.settings.redis_emulated,
            worker=state.settings.worker_expected,
        )
        components = [Component.model_validate(check) for check in checks]
    return Dashboard(
        generated_at=datetime.now(UTC),
        departments=departments,
        missions=recent,
        pending_approvals=approvals.count_pending(db, organization_id)
        if APPROVALS_READ in permissions
        else None,
        components=components,
        recent_activity=activity,
    )
