"""Backend error handling.

Registers handlers that convert uncaught exceptions into a consistent JSON
envelope and log them through the Nexus logger.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from core.llm.errors import (
    ModelNotFoundError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderNotFoundError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from core.skills.errors import (
    SkillDependencyError,
    SkillError,
    SkillInstallError,
    SkillNotFoundError,
    SkillValidationError,
)
from core.tools.errors import (
    ToolError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolValidationError,
)

# Maps a provider error type to the HTTP status the API caller should see.
_PROVIDER_STATUS: list[tuple[type[ProviderError], int]] = [
    (ProviderAuthError, 401),
    (ProviderRateLimitError, 429),
    (ProviderTimeoutError, 504),
    (ProviderConnectionError, 502),
    (ProviderNotFoundError, 404),
    (ModelNotFoundError, 404),
]

# Maps a skill error type to the HTTP status the API caller should see.
_SKILL_STATUS: list[tuple[type[SkillError], int]] = [
    (SkillNotFoundError, 404),
    (SkillValidationError, 422),
    (SkillDependencyError, 409),
    (SkillInstallError, 400),
]

# Maps a tool error type to the HTTP status the API caller should see.
_TOOL_STATUS: list[tuple[type[ToolError], int]] = [
    (ToolNotFoundError, 404),
    (ToolValidationError, 422),
    (ToolPermissionError, 403),
]


def _provider_status(exc: ProviderError) -> int:
    for error_type, status in _PROVIDER_STATUS:
        if isinstance(exc, error_type):
            return status
    return 502


def _skill_status(exc: SkillError) -> int:
    for error_type, status in _SKILL_STATUS:
        if isinstance(exc, error_type):
            return status
    return 400


def _tool_status(exc: ToolError) -> int:
    for error_type, status in _TOOL_STATUS:
        if isinstance(exc, error_type):
            return status
    return 400


def _envelope(error_type: str, message, *, path: str, status: int, **extra) -> dict:
    return {
        "error": {
            "type": error_type,
            "status": status,
            "message": message,
            "path": path,
            **extra,
        }
    }


def register_exception_handlers(app: FastAPI, logger: logging.Logger) -> None:
    """Attach JSON error handlers to *app*."""

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        logger.warning("HTTP %s on %s: %s", exc.status_code, request.url.path, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(
                "http_error", exc.detail, path=request.url.path, status=exc.status_code
            ),
        )

    @app.exception_handler(ProviderError)
    async def _provider_error(request: Request, exc: ProviderError) -> JSONResponse:
        status = _provider_status(exc)
        logger.warning("Provider error on %s: %s", request.url.path, exc.message)
        return JSONResponse(
            status_code=status,
            content=_envelope(
                "provider_error",
                exc.message,
                path=request.url.path,
                status=status,
                provider=exc.provider,
                retryable=exc.retryable,
            ),
        )

    @app.exception_handler(SkillError)
    async def _skill_error(request: Request, exc: SkillError) -> JSONResponse:
        status = _skill_status(exc)
        logger.warning("Skill error on %s: %s", request.url.path, exc.message)
        return JSONResponse(
            status_code=status,
            content=_envelope(
                "skill_error",
                exc.message,
                path=request.url.path,
                status=status,
                skill=exc.skill,
            ),
        )

    @app.exception_handler(ToolError)
    async def _tool_error(request: Request, exc: ToolError) -> JSONResponse:
        status = _tool_status(exc)
        logger.warning("Tool error on %s: %s", request.url.path, exc.message)
        return JSONResponse(
            status_code=status,
            content=_envelope(
                "tool_error",
                exc.message,
                path=request.url.path,
                status=status,
                tool=exc.tool,
                retryable=exc.retryable,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning("Validation error on %s: %s", request.url.path, exc.errors())
        return JSONResponse(
            status_code=422,
            content=_envelope(
                "validation_error",
                "Request validation failed",
                path=request.url.path,
                status=422,
                details=exc.errors(),
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content=_envelope(
                "unhandled_error",
                "Internal server error",
                path=request.url.path,
                status=500,
            ),
        )
