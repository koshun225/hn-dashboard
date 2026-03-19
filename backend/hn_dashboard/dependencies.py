"""FastAPI dependency providers for the HN Dashboard backend.

All dependency functions follow the FastAPI convention of returning the
dependency value (or raising :class:`~hn_dashboard.exceptions.ApiException`)
and are intended to be used with ``Depends()``.
"""

from __future__ import annotations

from fastapi import Request

from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient


def get_cache_store(request: Request) -> CacheStore:
    """Return the shared :class:`~hn_dashboard.core.cache_store.CacheStore`.

    The store is initialised during application startup (see
    :mod:`hn_dashboard.lifespan`) and attached to ``app.state``.

    Args:
        request: The current HTTP request, used to access ``app.state``.

    Returns:
        The application-wide :class:`~hn_dashboard.core.cache_store.CacheStore`
        instance.
    """
    return request.app.state.cache_store


def get_duckdb_client() -> DuckDBClient:
    """Return a configured :class:`~hn_dashboard.core.duckdb_client.DuckDBClient`.

    A new client instance is created on each call using the settings from
    :data:`hn_dashboard.config.settings`.  The client itself is lightweight
    (no persistent connection) so construction is cheap.

    Returns:
        A :class:`~hn_dashboard.core.duckdb_client.DuckDBClient` ready for
        use in route handlers.
    """
    return DuckDBClient(
        extension_dir=settings.duckdb_extension_dir,
        http_timeout_ms=settings.duckdb_http_timeout_ms,
        query_timeout_ms=settings.duckdb_query_timeout_ms,
    )
