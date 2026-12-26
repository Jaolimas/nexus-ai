from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from backend.core.context import correlation_id
from backend.core.errors import AppError


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    fields: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    current = correlation_id.get()
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "correlation_id": str(current) if current else None,
    }
    if fields:
        error["fields"] = fields
    return JSONResponse({"error": error}, status_code=status_code, headers=headers)


def _app_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, AppError)  # noqa: S101
    return error_response(error.status_code, error.code, error.message, headers=error.headers)


def _validation_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101
    # Só local e tipo: o valor enviado pode ser uma senha e não deve voltar na resposta.
    fields = [
        {"path": ".".join(str(part) for part in item["loc"]), "type": item["type"]}
        for item in error.errors()
    ]
    return error_response(422, "invalid_request", "Confira os dados enviados.", fields=fields)


def _http_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101
    known = {
        404: ("not_found", "Endereço não encontrado."),
        405: ("method_not_allowed", "Método não permitido neste endereço."),
    }
    code, message = known.get(error.status_code, ("http_error", "A requisição não foi aceita."))
    return error_response(error.status_code, code, message)


def _database_unavailable(_: Request, __: Exception) -> JSONResponse:
    return error_response(
        503, "service_unavailable", "O banco de dados não respondeu. Tente novamente em instantes."
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(OperationalError, _database_unavailable)
    app.add_exception_handler(PoolTimeoutError, _database_unavailable)
