"""Custom exception types and FastAPI exception handlers.

Defines :class:`ApiException` as the project-wide application exception and
provides four handler functions that convert Python exceptions into
structured JSON responses matching the :class:`~hn_dashboard.models.responses.ApiErrorResponse`
envelope.
"""

from __future__ import annotations

import duckdb
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from hn_dashboard.models.responses import ApiErrorDetail, ApiErrorResponse


class ApiException(Exception):
    """Application-level exception that carries an HTTP status code.

    Args:
        status_code: HTTP status code to return (e.g. 400, 404, 500).
        code: Machine-readable error code (e.g. ``"INVALID_KEYWORD"``).
        message: Human-readable description of the error.
        param: Optional name of the request parameter that caused the
            error.
        details: Optional dict of extra context (e.g. constraint values).
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        param: str | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.param = param
        self.details = details


# ---------------------------------------------------------------------------
# Handler helpers
# ---------------------------------------------------------------------------


def _error_response(
    status_code: int,
    code: str,
    message: str,
    param: str | None = None,
    details: dict | None = None,
) -> JSONResponse:
    """Build a :class:`JSONResponse` using the :class:`ApiErrorResponse` envelope."""
    body = ApiErrorResponse(
        error=ApiErrorDetail(
            code=code,
            message=message,
            param=param,
            details=details,
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(),
    )


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


async def api_exception_handler(request: Request, exc: ApiException) -> JSONResponse:
    """Convert :class:`ApiException` to a JSON error response.

    Args:
        request: The incoming HTTP request (unused but required by FastAPI).
        exc: The raised :class:`ApiException`.

    Returns:
        A :class:`JSONResponse` with the exception's status code and
        a structured :class:`ApiErrorResponse` body.
    """
    return _error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        param=exc.param,
        details=exc.details,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Convert Pydantic :class:`RequestValidationError` to a JSON 422 response.

    Args:
        request: The incoming HTTP request.
        exc: The raised :class:`RequestValidationError`.

    Returns:
        A 422 :class:`JSONResponse` with code ``"VALIDATION_ERROR"`` and the
        first validation error location used as the ``param`` value.
    """
    errors = exc.errors()
    first_param: str | None = None
    if errors:
        loc = errors[0].get("loc", ())
        # loc is a tuple like ('query', 'keyword') — use the last segment
        if loc:
            first_param = str(loc[-1])

    return _error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        param=first_param,
        details={"errors": errors},
    )


async def duckdb_exception_handler(request: Request, exc: duckdb.Error) -> JSONResponse:
    """Convert a :class:`duckdb.Error` to an appropriate HTTP error response.

    Applies the following mapping based on the exception message content
    (case-insensitive):

    * ``"timeout"`` in message → 504 ``QUERY_TIMEOUT``
    * ``"http"`` or ``"connection"`` in message → 503 ``UPSTREAM_UNAVAILABLE``
    * anything else → 500 ``INTERNAL_ERROR``

    Args:
        request: The incoming HTTP request.
        exc: The raised :class:`duckdb.Error`.

    Returns:
        A :class:`JSONResponse` with the mapped status code and a structured
        error body.
    """
    msg = str(exc).lower()

    if "timeout" in msg:
        return _error_response(
            status_code=504,
            code="QUERY_TIMEOUT",
            message="The upstream data query timed out. Please try again.",
        )
    if "http" in msg or "connection" in msg:
        return _error_response(
            status_code=503,
            code="UPSTREAM_UNAVAILABLE",
            message="The upstream data source is currently unavailable.",
        )
    return _error_response(
        status_code=500,
        code="INTERNAL_ERROR",
        message="An unexpected database error occurred.",
    )


async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Convert any unhandled :class:`Exception` to a 500 JSON response.

    This is a catch-all handler of last resort.  More specific exceptions
    should be handled by the other handlers registered before this one.

    Args:
        request: The incoming HTTP request.
        exc: The raised exception.

    Returns:
        A 500 :class:`JSONResponse` with code ``"INTERNAL_ERROR"``.
    """
    return _error_response(
        status_code=500,
        code="INTERNAL_ERROR",
        message="An internal server error occurred.",
    )
