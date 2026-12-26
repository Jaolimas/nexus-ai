import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import APIRouter, FastAPI
from fastapi.concurrency import run_in_threadpool

from apps.api.errors import register_error_handlers
from apps.api.middleware.origin import OriginGuardMiddleware
from apps.api.middleware.read_only import ReadOnlyMiddleware
from apps.api.middleware.request_context import RequestContextMiddleware
from apps.api.routes import (
    agents,
    analytics,
    approvals,
    audit,
    auth,
    dashboard,
    health,
    integrations,
    knowledge,
    missions,
    organization,
    reports,
    skills,
    system,
    workflows,
)
from backend.ai.ports import ModelProvider
from backend.core.config import Settings
from backend.knowledge.embeddings import Embedder
from backend.services import MAINTENANCE_SECONDS, build_services
from backend.system.startup import verify_database


def create_app(
    settings: Settings,
    provider: ModelProvider | None = None,
    embedder: Embedder | None = None,
) -> FastAPI:
    inline = settings.execution_mode == "inline" and not settings.demo_mode
    services = build_services(settings, provider, embedder, executes=inline)

    async def maintenance() -> None:
        while True:
            await run_in_threadpool(services.maintain)
            await asyncio.sleep(MAINTENANCE_SECONDS)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await run_in_threadpool(verify_database, services.engine, settings)
        # Com o worker separado, a manutenção é dele. Na demonstração os dados não mudam.
        task = asyncio.create_task(maintenance()) if inline else None
        yield
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        services.shutdown()

    app = FastAPI(
        title="NEXUS AI",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = services.engine
    app.state.session_factory = services.sessions
    app.state.gateway = services.gateway
    app.state.approvals = services.approvals
    app.state.knowledge = services.knowledge
    app.state.agents = services.agents
    app.state.missions = services.missions
    app.state.redis = services.redis

    register_error_handlers(app)
    if settings.demo_mode:
        app.add_middleware(ReadOnlyMiddleware)
    app.add_middleware(OriginGuardMiddleware, allowed_origin=settings.frontend_url)
    # Adicionado por último para envolver tudo, inclusive as recusas de origem.
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health.router)
    v1 = APIRouter(prefix="/api/v1")
    for module in (
        auth,
        dashboard,
        organization,
        agents,
        skills,
        integrations,
        workflows,
        missions,
        reports,
        approvals,
        knowledge,
        analytics,
        system,
        audit,
    ):
        v1.include_router(module.router)
    app.include_router(v1)
    return app
