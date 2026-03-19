"""FastAPI lifespan context manager for the HN Dashboard backend.

Handles startup and shutdown side-effects:

* Startup: pre-install the DuckDB ``httpfs`` extension (best-effort) so
  that remote Parquet reads are available without network access at
  query time.  Sets ``app.state.duckdb_extension_loaded``.
* Startup: initialise the :class:`~hn_dashboard.core.cache_store.CacheStore`
  and store it in ``app.state.cache_store``.
* Shutdown: close the :class:`~hn_dashboard.core.cache_store.CacheStore`
  connection.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import duckdb
from fastapi import FastAPI

from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore

logger = logging.getLogger(__name__)


def _preinstall_httpfs(extension_dir: str | None) -> bool:
    """Try to INSTALL and LOAD the DuckDB httpfs extension.

    This is a best-effort operation.  If it fails (e.g. in an
    air-gapped environment or during unit tests), the function logs a
    warning and returns ``False`` rather than raising.

    Args:
        extension_dir: Optional path to the DuckDB extension directory.
            When ``None`` DuckDB uses its default home directory.

    Returns:
        ``True`` if the extension was successfully loaded, ``False``
        otherwise.
    """
    config: dict = {
        "autoinstall_known_extensions": True,
        "autoload_known_extensions": True,
    }
    if extension_dir:
        config["extension_directory"] = extension_dir

    try:
        conn = duckdb.connect(config=config)
        try:
            conn.execute("INSTALL httpfs")
            conn.execute("LOAD httpfs")
        finally:
            conn.close()
        logger.info("DuckDB httpfs extension loaded successfully")
        return True
    except Exception as exc:
        logger.warning("Failed to preinstall DuckDB httpfs extension: %s", exc)
        return False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Async context manager managing application startup and shutdown.

    Startup actions (executed before the application starts accepting
    requests):

    1. Pre-install the DuckDB ``httpfs`` extension and record whether it
       succeeded in ``app.state.duckdb_extension_loaded``.
    2. Initialise a :class:`~hn_dashboard.core.cache_store.CacheStore`
       backed by the configured SQLite path and store it in
       ``app.state.cache_store``.

    Shutdown actions (executed after the last request is processed):

    1. Close the :class:`~hn_dashboard.core.cache_store.CacheStore`
       connection.

    Args:
        app: The :class:`fastapi.FastAPI` application instance.

    Yields:
        Control to the application for the duration of its lifetime.
    """
    # ------------------------------------------------------------------
    # Startup
    # ------------------------------------------------------------------
    extension_dir = str(settings.duckdb_extension_dir) if settings.duckdb_extension_dir else None
    app.state.duckdb_extension_loaded = _preinstall_httpfs(extension_dir)

    cache_store = CacheStore(settings.sqlite_path)
    cache_store.init_db()
    app.state.cache_store = cache_store

    logger.info("HN Dashboard backend started")

    # ------------------------------------------------------------------
    # Hand control to the application
    # ------------------------------------------------------------------
    yield

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------
    if cache_store._conn is not None:
        cache_store._conn.close()
        cache_store._conn = None

    logger.info("HN Dashboard backend stopped")
