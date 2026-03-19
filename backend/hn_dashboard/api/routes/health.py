"""Health check API routes for the HN Dashboard backend.

Provides two endpoints:

* ``GET /api/health``      — Shallow check: extension state, SQLite ping,
  last batch timestamp.  Never blocks on network I/O.
* ``GET /api/health/deep`` — Deep check: issues a live DuckDB query against
  the remote Parquet source and reports latency.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient
from hn_dashboard.dependencies import get_cache_store, get_duckdb_client
from hn_dashboard.models.responses import HealthDeepResponse, HealthResponse

router = APIRouter(prefix="/api")

_NO_CACHE = "no-cache"


@router.get("/health", response_model=HealthResponse)
def health(
    request: Request,
    cache_store: CacheStore = Depends(get_cache_store),
) -> JSONResponse:
    """Shallow health check.

    Inspects in-process state without making any network calls.

    Returns:
        200 when all subsystems are healthy; 503 otherwise.
    """
    duckdb_extension_loaded: bool = getattr(
        request.app.state, "duckdb_extension_loaded", False
    )

    # Probe SQLite by asking the cache store for metadata.
    try:
        cache_store.get_metadata("__health_probe__")
        sqlite_status = "available"
    except Exception:
        sqlite_status = "unavailable"

    last_batch_at: str | None = cache_store.get_metadata("last_batch_at")

    sqlite_ok = sqlite_status == "available"
    degraded = not sqlite_ok or not duckdb_extension_loaded
    overall = "ok" if not degraded else "degraded"
    status_code = 200 if not degraded else 503

    body = HealthResponse(
        status=overall,
        duckdb_extension_loaded=duckdb_extension_loaded,
        sqlite=sqlite_status,
        last_batch_at=last_batch_at,
    )
    return JSONResponse(
        content=body.model_dump(),
        status_code=status_code,
        headers={"Cache-Control": _NO_CACHE},
    )


@router.get("/health/deep", response_model=HealthDeepResponse)
def health_deep(
    client: DuckDBClient = Depends(get_duckdb_client),
) -> JSONResponse:
    """Deep health check.

    Issues a minimal live query against the remote Parquet source and
    reports the outcome and latency.  This call may take several seconds
    if the remote source is slow or unavailable.

    Returns:
        200 when the remote query succeeds; 503 otherwise.
    """
    success, duration_ms = client.health_check_deep(settings.hn_parquet_path)

    body = HealthDeepResponse(
        status="ok" if success else "degraded",
        duckdb_remote_query="available" if success else "unavailable",
        query_duration_ms=duration_ms if success else None,
        error=None if success else "Remote DuckDB query failed.",
    )
    status_code = 200 if success else 503
    return JSONResponse(
        content=body.model_dump(),
        status_code=status_code,
        headers={"Cache-Control": _NO_CACHE},
    )
