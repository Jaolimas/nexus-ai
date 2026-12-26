from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from apps.api.dependencies.core import require_permission
from backend.identity.models import UserSession
from backend.identity.rbac import SYSTEM_READ
from backend.system.health import check_components

router = APIRouter(prefix="/system", tags=["system"])


class Component(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: Literal["ok", "down"]
    latency_ms: float | None
    detail: str


class SystemStatus(BaseModel):
    environment: str
    version: str
    checked_at: datetime
    components: list[Component]


@router.get("/status")
def read_status(
    request: Request,
    _: Annotated[UserSession, Depends(require_permission(SYSTEM_READ))],
) -> SystemStatus:
    state = request.app.state
    components = check_components(
        state.engine,
        state.redis,
        redis_emulated=state.settings.redis_emulated,
        worker=state.settings.worker_expected,
    )
    return SystemStatus(
        environment=state.settings.app_env,
        version=request.app.version,
        checked_at=datetime.now(UTC),
        components=[Component.model_validate(component) for component in components],
    )
