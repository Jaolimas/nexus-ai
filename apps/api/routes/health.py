"""Verificações para orquestradores. São públicas e por isso não expõem versões nem erros."""

from fastapi import APIRouter, Request, Response

from backend.system.health import check_components

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request, response: Response) -> dict[str, str]:
    state = request.app.state
    components = check_components(
        state.engine, state.redis, redis_emulated=state.settings.redis_emulated
    )
    if all(component.status == "ok" for component in components):
        return {"status": "ok"}
    response.status_code = 503
    return {"status": "unavailable"}
