"""DuckDB client for querying Parquet-backed HN data.

Provides keyword search with yearly/monthly granularity and a deep
health-check that probes the configured Parquet source directly.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import duckdb

from hn_dashboard.core.keyword_utils import escape_like, normalize_keyword


class DuckDBClient:
    """Thin wrapper around DuckDB for HN Parquet queries.

    A new in-process DuckDB connection is created for each query so
    that timeouts and configuration are applied fresh each time without
    holding a persistent connection that could become stale.

    Args:
        extension_dir: Optional path to the DuckDB extensions directory.
            When provided the directory is set as ``extension_directory``
            on the connection so that pre-installed extensions (e.g.
            ``httpfs``) are loaded from the local filesystem rather than
            downloaded.
        http_timeout_ms: Timeout in milliseconds for HTTP/S3 requests
            made by the ``httpfs`` extension.  Applied via
            ``SET http_timeout`` only when the extension is already
            loaded.  Defaults to 30 000.
        query_timeout_ms: Maximum wall-clock time in milliseconds that
            any single query is allowed to run.  Applied via
            ``SET query_timeout`` when that setting is recognised by the
            connected DuckDB instance.  Defaults to 30 000.
    """

    def __init__(
        self,
        extension_dir: str | Path | None = None,
        http_timeout_ms: int = 30_000,
        query_timeout_ms: int = 30_000,
    ) -> None:
        self._extension_dir = Path(extension_dir) if extension_dir is not None else None
        self._http_timeout_ms = http_timeout_ms
        self._query_timeout_ms = query_timeout_ms

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _create_connection(self) -> duckdb.DuckDBPyConnection:
        """Create and configure a new DuckDB in-process connection.

        Applies the ``extension_directory``, ``http_timeout`` (when
        httpfs is loaded), and ``query_timeout`` (when supported).  The
        caller is responsible for closing the returned connection.

        Returns:
            A configured :class:`duckdb.DuckDBPyConnection`.
        """
        config: dict[str, Any] = {
            # Prevent DuckDB from trying to reach the network to download
            # extensions during unit tests or air-gapped environments.
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
        }
        if self._extension_dir is not None:
            config["extension_directory"] = str(self._extension_dir)

        conn = duckdb.connect(config=config)

        # http_timeout is only available after httpfs is loaded.
        # query_timeout is not available in all DuckDB versions.
        # Both are applied with best-effort — errors are silently ignored
        # so that the client works in local / test environments where the
        # extensions are not installed.
        try:
            conn.execute(f"SET http_timeout = {self._http_timeout_ms}")
        except duckdb.Error:
            pass

        try:
            conn.execute(f"SET query_timeout = {self._query_timeout_ms}")
        except duckdb.Error:
            pass

        return conn

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search_keyword(
        self,
        parquet_path: str,
        keyword: str,
        granularity: str,
        start_year: int,
        end_year: int,
    ) -> list[dict[str, Any]]:
        """Query a Parquet file for posts matching *keyword*.

        Only rows with ``type = 1`` (stories) and ``YEAR(time)`` within
        [*start_year*, *end_year*] are considered.  The match is
        case-insensitive (``LOWER(title) LIKE '%<keyword>%'``), and
        LIKE special characters in *keyword* are escaped automatically.

        Args:
            parquet_path: Filesystem or remote path to the Parquet
                file(s) to scan (passed to ``read_parquet``).
            keyword: The raw keyword string to search for.
            granularity: ``"yearly"`` or ``"monthly"``.  Any other
                value is treated as yearly.
            start_year: Inclusive lower bound for ``YEAR(time)``.
            end_year: Inclusive upper bound for ``YEAR(time)``.

        Returns:
            A list of dicts with keys ``period``, ``post_count``
            (``int``), and ``avg_score`` (``float``), ordered by
            period ascending.  An empty list is returned when there are
            no matching rows.
        """
        norm = normalize_keyword(keyword)
        escaped = escape_like(norm)
        like_pattern = f"%{escaped}%"

        if granularity == "monthly":
            period_expr = "STRFTIME('%Y-%m', time)"
        else:
            period_expr = "CAST(YEAR(time) AS VARCHAR)"

        sql = f"""
            SELECT
                {period_expr} AS period,
                COUNT(*)::INTEGER AS post_count,
                ROUND(AVG(score), 1)::DOUBLE AS avg_score
            FROM read_parquet(?)
            WHERE type = 1
              AND LOWER(title) LIKE ?
              AND YEAR(time) BETWEEN ? AND ?
            GROUP BY period
            ORDER BY period
        """

        conn = self._create_connection()
        try:
            rows = conn.execute(sql, [parquet_path, like_pattern, start_year, end_year]).fetchall()
        finally:
            conn.close()

        return [
            {
                "period": row[0],
                "post_count": int(row[1]),
                "avg_score": float(row[2]),
            }
            for row in rows
        ]

    def health_check_deep(
        self,
        parquet_path: str,
    ) -> tuple[bool, int]:
        """Probe the Parquet source with a minimal live query.

        Executes ``SELECT 1 FROM read_parquet(...) LIMIT 1`` with a
        hard 5-second query timeout (applied best-effort) and reports
        whether it succeeded along with the elapsed wall-clock time.

        Args:
            parquet_path: Filesystem or remote path to the Parquet
                file(s) to probe.

        Returns:
            A 2-tuple ``(success, duration_ms)`` where *success* is
            ``True`` if the query returned without error, and
            *duration_ms* is the measured latency in milliseconds (an
            integer).
        """
        sql = "SELECT 1 FROM read_parquet(?) LIMIT 1"

        t0 = time.monotonic()
        conn = self._create_connection()
        try:
            # Override with a shorter 5-second timeout for the health probe.
            try:
                conn.execute("SET query_timeout = 5000")
            except duckdb.Error:
                pass
            conn.execute(sql, [parquet_path]).fetchone()
            duration_ms = int((time.monotonic() - t0) * 1000)
            return True, duration_ms
        except Exception:
            duration_ms = int((time.monotonic() - t0) * 1000)
            return False, duration_ms
        finally:
            conn.close()
