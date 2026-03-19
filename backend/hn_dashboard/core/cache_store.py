"""SQLite-backed cache store for the HN Dashboard backend.

Provides thread-safe read/write access to four tables:

* ``search_cache``  – per-keyword time-series query results with TTL.
* ``trending``      – pre-computed trending keyword lists per period.
* ``stats``         – global dashboard statistics (key/value).
* ``metadata``      – arbitrary application metadata (key/value).

All mutating operations are protected by a ``threading.Lock`` so a
single :class:`CacheStore` instance can safely be shared across
multiple request-handler threads.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from hn_dashboard.core.keyword_utils import normalize_keyword


class CacheStore:
    """Thread-safe SQLite cache for search results, trending data, and stats.

    Args:
        db_path: Filesystem path to the SQLite database file.  The file
            and any missing parent directories are created on first use.
    """

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_conn(self) -> sqlite3.Connection:
        """Return the shared SQLite connection.

        Raises:
            RuntimeError: If :meth:`init_db` has not been called yet.
        """
        if self._conn is None:
            raise RuntimeError(
                "CacheStore connection is not initialised. Call init_db() first."
            )
        return self._conn

    # ------------------------------------------------------------------
    # Schema
    # ------------------------------------------------------------------

    def init_db(self) -> None:
        """Open the SQLite connection, create tables, and enable WAL mode.

        Eagerly establishes the connection so that all subsequent calls
        to :meth:`_get_conn` are race-free.  Safe to call multiple times
        (uses ``CREATE TABLE IF NOT EXISTS``).
        """
        if self._conn is None:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(
                str(self._db_path),
                check_same_thread=False,
            )
            self._conn.row_factory = sqlite3.Row
        conn = self._conn
        with self._lock:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS search_cache (
                    keyword      TEXT NOT NULL COLLATE NOCASE,
                    granularity  TEXT NOT NULL,
                    start_year   INTEGER NOT NULL,
                    end_year     INTEGER NOT NULL,
                    data         TEXT NOT NULL,
                    expires_at   REAL NOT NULL,
                    created_at   TEXT DEFAULT (datetime('now')),
                    PRIMARY KEY (keyword, granularity, start_year, end_year)
                );

                CREATE INDEX IF NOT EXISTS idx_search_cache_expires
                    ON search_cache (expires_at);

                CREATE TABLE IF NOT EXISTS trending (
                    period       TEXT NOT NULL,
                    keyword      TEXT NOT NULL,
                    post_count   INTEGER,
                    change_pct   REAL,
                    direction    TEXT,
                    sparkline    TEXT,
                    built_at     TEXT NOT NULL,
                    sort_order   INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (period, keyword)
                );

                CREATE TABLE IF NOT EXISTS stats (
                    key      TEXT PRIMARY KEY,
                    value    TEXT NOT NULL,
                    built_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS metadata (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            conn.commit()

    # ------------------------------------------------------------------
    # search_cache
    # ------------------------------------------------------------------

    def get_search_cache(
        self,
        keyword: str,
        granularity: str,
        start_year: int,
        end_year: int,
    ) -> list[dict[str, Any]] | None:
        """Return cached search data, or ``None`` if missing or expired.

        Args:
            keyword: Search keyword (normalised before lookup).
            granularity: Time granularity string (e.g. ``"monthly"``).
            start_year: Inclusive start year of the query range.
            end_year: Inclusive end year of the query range.

        Returns:
            Deserialised list of result dicts, or ``None``.
        """
        key = normalize_keyword(keyword)
        conn = self._get_conn()
        now = time.time()
        row = conn.execute(
            """
            SELECT data FROM search_cache
            WHERE keyword = ? AND granularity = ?
              AND start_year = ? AND end_year = ?
              AND expires_at > ?
            """,
            (key, granularity, start_year, end_year, now),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["data"])

    def set_search_cache(
        self,
        keyword: str,
        granularity: str,
        start_year: int,
        end_year: int,
        data: list[dict[str, Any]],
        ttl_seconds: int = 7 * 24 * 3600,
    ) -> None:
        """Store search results in the cache with a TTL.

        Args:
            keyword: Search keyword (normalised before storage).
            granularity: Time granularity string.
            start_year: Inclusive start year.
            end_year: Inclusive end year.
            data: Serialisable list of result dicts.
            ttl_seconds: Seconds until the entry expires.  Use a
                negative value to immediately expire the entry (useful
                in tests).
        """
        key = normalize_keyword(keyword)
        expires_at = time.time() + ttl_seconds
        conn = self._get_conn()
        with self._lock:
            conn.execute(
                """
                INSERT OR REPLACE INTO search_cache
                    (keyword, granularity, start_year, end_year, data, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (key, granularity, start_year, end_year, json.dumps(data), expires_at),
            )
            conn.commit()

    def get_search_cache_stale(
        self,
        keyword: str,
        granularity: str,
        start_year: int,
        end_year: int,
    ) -> list[dict[str, Any]] | None:
        """Return cached data regardless of TTL (stale-fallback read).

        Used when the upstream data source is unavailable and serving
        expired data is preferable to returning an error.

        Args:
            keyword: Search keyword (normalised before lookup).
            granularity: Time granularity string.
            start_year: Inclusive start year.
            end_year: Inclusive end year.

        Returns:
            Deserialised list of result dicts, or ``None`` if no row
            exists at all.
        """
        key = normalize_keyword(keyword)
        conn = self._get_conn()
        row = conn.execute(
            """
            SELECT data FROM search_cache
            WHERE keyword = ? AND granularity = ?
              AND start_year = ? AND end_year = ?
            """,
            (key, granularity, start_year, end_year),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["data"])

    # ------------------------------------------------------------------
    # trending
    # ------------------------------------------------------------------

    def get_trending(self, period: str) -> list[dict[str, Any]]:
        """Return trending keywords for a period, ordered by change_pct desc.

        NULL ``change_pct`` values are sorted last.

        Args:
            period: Period identifier (e.g. ``"week"``, ``"month"``).

        Returns:
            List of keyword dicts with ``sparkline`` deserialised to a
            Python list.  Empty list if no data exists for ``period``.
        """
        conn = self._get_conn()
        rows = conn.execute(
            """
            SELECT keyword, post_count, change_pct, direction, sparkline
            FROM trending
            WHERE period = ?
            ORDER BY change_pct DESC NULLS LAST, sort_order ASC
            """,
            (period,),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            entry = dict(row)
            entry["sparkline"] = json.loads(entry["sparkline"] or "[]")
            result.append(entry)
        return result

    def set_trending(self, period: str, keywords: list[dict[str, Any]]) -> None:
        """Atomically replace all trending data for a period.

        Performs a DELETE then bulk INSERT inside a single transaction.

        Args:
            period: Period identifier.
            keywords: List of keyword dicts.  Each dict must contain at
                minimum ``keyword``, ``post_count``, ``change_pct``,
                ``direction``, and ``sparkline``.
        """
        conn = self._get_conn()
        built_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            conn.execute("DELETE FROM trending WHERE period = ?", (period,))
            for idx, kw in enumerate(keywords):
                conn.execute(
                    """
                    INSERT INTO trending
                        (period, keyword, post_count, change_pct,
                         direction, sparkline, built_at, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        period,
                        kw["keyword"],
                        kw.get("post_count"),
                        kw.get("change_pct"),
                        kw.get("direction"),
                        json.dumps(kw.get("sparkline", [])),
                        built_at,
                        idx,
                    ),
                )
            conn.commit()

    # ------------------------------------------------------------------
    # stats
    # ------------------------------------------------------------------

    def get_stats(self) -> dict[str, str]:
        """Return all stats as a flat string-to-string dict.

        Returns:
            Dict of ``{key: value}`` pairs.  Empty dict if no stats
            have been stored yet.
        """
        conn = self._get_conn()
        rows = conn.execute("SELECT key, value FROM stats").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def set_stats(self, stats: dict[str, str]) -> None:
        """Upsert stats entries.

        Args:
            stats: Mapping of stat key to string value.
        """
        conn = self._get_conn()
        built_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for key, value in stats.items():
                conn.execute(
                    "INSERT OR REPLACE INTO stats (key, value, built_at) VALUES (?, ?, ?)",
                    (key, value, built_at),
                )
            conn.commit()

    # ------------------------------------------------------------------
    # metadata
    # ------------------------------------------------------------------

    def get_metadata(self, key: str) -> str | None:
        """Return a metadata value by key.

        Args:
            key: Metadata key.

        Returns:
            The stored string value, or ``None`` if the key does not
            exist.
        """
        conn = self._get_conn()
        row = conn.execute(
            "SELECT value FROM metadata WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row is not None else None

    def set_metadata(self, key: str, value: str) -> None:
        """Upsert a single metadata entry.

        Args:
            key: Metadata key.
            value: String value to store.
        """
        conn = self._get_conn()
        with self._lock:
            conn.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                (key, value),
            )
            conn.commit()

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------

    def cleanup_expired(self) -> int:
        """Delete all expired search_cache entries.

        Returns:
            Number of rows deleted.
        """
        conn = self._get_conn()
        now = time.time()
        with self._lock:
            cursor = conn.execute(
                "DELETE FROM search_cache WHERE expires_at <= ?", (now,)
            )
            conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        """Close the underlying SQLite connection if open.

        After calling this method the instance should no longer be used.
        Subsequent calls to :meth:`close` are safe (no-op).
        """
        if self._conn is not None:
            self._conn.close()
            self._conn = None
