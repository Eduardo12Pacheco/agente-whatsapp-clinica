"""JSON error envelope and exception handlers for the local API (D24).

Errors always look like ``{"error": {"code", "message", "details"}}`` with a
Spanish message; details and messages pass through PII redaction.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["ApiError", "install_error_handlers", "json_error"]


class ApiError(Exception):
    """Domain/API error with an HTTP status and a stable snake_case code."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers or {}
        super().__init__(message)


def json_error(
    status_code: int,
    code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build one redacted error response."""
    safe_details = {
        key: redact_pii(value) if isinstance(value, str) else value
        for key, value in (details or {}).items()
    }
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": redact_pii(message),
                "details": safe_details,
            }
        },
        headers=headers,
    )


def install_error_handlers(app: FastAPI) -> None:
    """Register the API error, validation and unexpected-error handlers."""

    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, error: ApiError) -> JSONResponse:
        return json_error(
            error.status_code,
            error.code,
            error.message,
            details=error.details,
            headers=error.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, error: RequestValidationError) -> JSONResponse:
        return json_error(
            422,
            "validation_error",
            "Los datos enviados no son válidos.",
            details={"errors": error.errors()},
        )

    @app.exception_handler(KeyError)
    async def _missing(_request: Request, error: KeyError) -> JSONResponse:
        return json_error(404, "not_found", "No se encontró el recurso solicitado.")

    @app.exception_handler(ValueError)
    async def _invalid(_request: Request, error: ValueError) -> JSONResponse:
        return json_error(400, "invalid_request", str(error))
