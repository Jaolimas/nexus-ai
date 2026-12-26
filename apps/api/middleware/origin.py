from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from apps.api.errors import error_response

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class OriginGuardMiddleware:
    """Defesa contra CSRF, somada ao cookie SameSite=Lax.

    Navegadores sempre enviam Origin em requisições que alteram estado. Clientes sem
    navegador podem omiti-lo, mas também não carregam cookies de terceiros.
    """

    def __init__(self, app: ASGIApp, *, allowed_origin: str) -> None:
        self._app = app
        self._allowed_origin = allowed_origin.rstrip("/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in _SAFE_METHODS:
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            cross_site = headers.get("sec-fetch-site") == "cross-site"
            if cross_site or (origin is not None and origin != self._allowed_origin):
                response = error_response(
                    403, "origin_not_allowed", "A origem desta requisição não é permitida."
                )
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)
