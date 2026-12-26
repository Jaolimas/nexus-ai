from starlette.types import ASGIApp, Receive, Scope, Send

from apps.api.errors import error_response

_ALLOWED = {
    "/api/v1/auth/login",
    "/api/v1/auth/logout",
    "/api/v1/auth/demo",
    # Usa POST para o texto da busca não ficar em endereços e logs, mas só lê.
    "/api/v1/documents/search",
}


class ReadOnlyMiddleware:
    """Na demonstração nada pode ser alterado, por nenhuma conta."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope["method"] not in {"GET", "HEAD", "OPTIONS"}
            and scope["path"] not in _ALLOWED
        ):
            response = error_response(
                403, "demo_read_only", "Esta é uma demonstração. Nada pode ser alterado."
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)
