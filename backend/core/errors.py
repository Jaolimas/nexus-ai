class AppError(Exception):
    """Erro esperado, com código estável para o cliente e mensagem para pessoas."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers or {}


class NotAuthenticated(AppError):
    status_code = 401
    code = "not_authenticated"


class InvalidCredentials(AppError):
    status_code = 401
    code = "invalid_credentials"


class PermissionDenied(AppError):
    status_code = 403
    code = "permission_denied"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class InvalidRequest(AppError):
    status_code = 422
    code = "invalid_request"


class TooManyAttempts(AppError):
    status_code = 429
    code = "too_many_attempts"


class ServiceUnavailable(AppError):
    status_code = 503
    code = "service_unavailable"
