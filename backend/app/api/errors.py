"""Structured API errors and FastAPI exception handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import SQLAlchemyError

from app.nodes.models import ModelCallError

logger = logging.getLogger(__name__)


class APIError(Exception):
    """An expected HTTP error with a stable machine-readable code."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_payload(
    *,
    code: str,
    message: str,
    details: Any | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _sanitize_validation_errors(
    errors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for item in errors:
        cleaned = {
            key: value
            for key, value in item.items()
            if key not in {"input", "ctx"}
        }
        sanitized.append(cleaned)
    return sanitized


async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(
            code=exc.code,
            message=exc.message,
            details=exc.details,
            request_id=_request_id(request),
        ),
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=error_payload(
            code="validation_error",
            message="Request validation failed",
            details=_sanitize_validation_errors(exc.errors()),
            request_id=_request_id(request),
        ),
    )


async def http_error_handler(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:
    code = "not_found" if exc.status_code == 404 else "http_error"
    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(
            code=code,
            message=str(exc.detail),
            request_id=_request_id(request),
        ),
        headers=exc.headers,
    )


async def model_error_handler(
    request: Request,
    exc: ModelCallError,
) -> JSONResponse:
    logger.warning("Model execution failed: %s", exc)
    return JSONResponse(
        status_code=502,
        content=error_payload(
            code="model_unavailable",
            message="Model execution failed",
            details={"tier": exc.tier, "retryable": exc.retryable},
            request_id=_request_id(request),
        ),
    )


async def slowapi_rate_limit_handler(
    request: Request,
    exc: RateLimitExceeded,
) -> JSONResponse:
    """Return the same structured envelope as the custom limiter."""

    return JSONResponse(
        status_code=429,
        headers={"Retry-After": "60"},
        content=error_payload(
            code="rate_limit_exceeded",
            message="Too many inference requests; retry later",
            details={"limit": str(getattr(exc, "detail", "12/minute"))},
            request_id=_request_id(request),
        ),
    )


async def database_error_handler(
    request: Request,
    exc: SQLAlchemyError,
) -> JSONResponse:
    logger.exception("Database operation failed")
    return JSONResponse(
        status_code=503,
        content=error_payload(
            code="database_error",
            message="Database operation failed",
            request_id=_request_id(request),
        ),
    )


async def unhandled_error_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception("Unhandled API error")
    return JSONResponse(
        status_code=500,
        content=error_payload(
            code="internal_error",
            message="An unexpected error occurred",
            request_id=_request_id(request),
        ),
    )


def register_exception_handlers(app: Any) -> None:
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    app.add_exception_handler(ModelCallError, model_error_handler)
    app.add_exception_handler(RateLimitExceeded, slowapi_rate_limit_handler)
    app.add_exception_handler(SQLAlchemyError, database_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)


__all__ = [
    "APIError",
    "api_error_handler",
    "database_error_handler",
    "error_payload",
    "http_error_handler",
    "model_error_handler",
    "register_exception_handlers",
    "slowapi_rate_limit_handler",
    "unhandled_error_handler",
    "validation_error_handler",
]
