from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from app.core.i18n import tr


class DomainError(Exception):
    """Errore previsto, con un messaggio adatto all'utente."""

    status_code = 400


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class RejectedError(DomainError):
    status_code = 422


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle(_: Request, error: DomainError) -> JSONResponse:
        return JSONResponse({"detail": tr(str(error))}, status_code=error.status_code)

    @app.exception_handler(HTTPException)
    async def handle_http(request: Request, error: HTTPException) -> Response:
        error.detail = tr(error.detail)
        return await http_exception_handler(request, error)
