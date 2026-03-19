"""FastAPI application factory for the HN Dashboard backend.

Creates and configures the :class:`fastapi.FastAPI` instance with:

* :mod:`hn_dashboard.lifespan` context manager for startup/shutdown.
* :class:`starlette.middleware.cors.CORSMiddleware` with settings from
  :data:`hn_dashboard.config.settings`.
* All four exception handlers from :mod:`hn_dashboard.exceptions`.
"""

from __future__ import annotations

import duckdb
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from hn_dashboard.config import settings
from hn_dashboard.exceptions import (
    ApiException,
    ApiErrorDetail,
    ApiErrorResponse,
    api_exception_handler,
    duckdb_exception_handler,
    general_exception_handler,
    validation_exception_handler,
)
from hn_dashboard.api.routes.health import router as health_router
from hn_dashboard.api.routes.search import router as search_router
from hn_dashboard.api.routes.stats import router as stats_router
from hn_dashboard.api.routes.trending import router as trending_router
from hn_dashboard.lifespan import lifespan

limiter = Limiter(key_func=get_remote_address)


async def _rate_limit_exceeded_handler(
    request: Request, exc: RateLimitExceeded
) -> JSONResponse:
    """Return a unified error envelope with a ``Retry-After`` header."""
    retry_after: str | None = None
    if hasattr(exc, "retry_after"):
        retry_after = str(exc.retry_after)

    body = ApiErrorResponse(
        error=ApiErrorDetail(
            code="RATE_LIMITED",
            message=f"Rate limit exceeded: {exc.detail}",
        )
    )
    headers: dict[str, str] = {}
    if retry_after is not None:
        headers["Retry-After"] = retry_after

    return JSONResponse(
        status_code=429,
        content=body.model_dump(),
        headers=headers or None,
    )


app = FastAPI(
    title="HN Trend Dashboard API",
    version="2.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type", "Accept"],
)

# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------

app.add_exception_handler(ApiException, api_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(duckdb.Error, duckdb_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(health_router)
app.include_router(stats_router)
app.include_router(trending_router)
app.include_router(search_router)
