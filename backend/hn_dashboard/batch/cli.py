"""Batch CLI for the HN Trend Dashboard backend.

Provides the ``build-cache`` command that pre-computes trending keyword
data for configured periods and populates the SQLite CacheStore so the
API can serve results without hitting DuckDB on every request.

Usage::

    python -m hn_dashboard.batch.cli build-cache

"""

from __future__ import annotations

import datetime
from typing import Any

import click
import structlog

from hn_dashboard.batch.builder import compute_trending_from_counts
from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Static configuration
# ---------------------------------------------------------------------------

KEYWORDS: list[str] = [
    "ai",
    "llm",
    "python",
    "javascript",
    "react",
    "vue",
    "rust",
    "go",
    "docker",
    "kubernetes",
    "typescript",
    "machine learning",
    "gpt",
    "chatgpt",
]

# Period name → (current window in years, previous window in years relative
# to the current window start).  The current window ends at the present year.
PERIODS: dict[str, dict[str, int]] = {
    "30d": {"current_years": 1, "previous_years": 1},
    "90d": {"current_years": 1, "previous_years": 1},
    "1y": {"current_years": 1, "previous_years": 1},
}

# Year ranges per period label, derived at runtime from the current date.
# For simplicity both "90d" and "1y" use year-level granularity from
# DuckDB (which operates on full years).  The CLI maps:
#   - "90d":  current = this year,  previous = last year
#   - "1y":   current = this year,  previous = last year
# (identical year windows; downstream sparkline resolution can differ).


def _year_ranges_for_period(period: str, reference_year: int) -> tuple[int, int, int, int]:
    """Return (cur_start, cur_end, prev_start, prev_end) year bounds for a period.

    Args:
        period: Period label, one of ``"30d"``, ``"90d"`` or ``"1y"``.
        reference_year: The current calendar year used as the anchor.

    Returns:
        Four-tuple of integer years:
        ``(current_start, current_end, previous_start, previous_end)``.
    """
    if period == "30d":
        # Current period: this year; previous period: last year
        # Uses data/ partition with date filter (today/ partition does not exist)
        return reference_year, reference_year, reference_year - 1, reference_year - 1
    elif period == "90d":
        # Current period: this year; previous period: last year
        return reference_year, reference_year, reference_year - 1, reference_year - 1
    elif period == "1y":
        # Current period: last 1 year (this year); previous: year before that
        return reference_year, reference_year, reference_year - 1, reference_year - 1
    else:
        raise ValueError(f"Unknown period: {period!r}")


def _sum_counts(rows: list[dict[str, Any]]) -> int:
    """Sum ``post_count`` values from DuckDB search result rows.

    Args:
        rows: List of row dicts as returned by
            :meth:`~hn_dashboard.core.duckdb_client.DuckDBClient.search_keyword`.

    Returns:
        Total post count as an integer.
    """
    return sum(row["post_count"] for row in rows)


def _build_sparkline(rows: list[dict[str, Any]]) -> list[int]:
    """Extract post counts from DuckDB rows as a sparkline list.

    Args:
        rows: List of row dicts ordered by period ascending.

    Returns:
        List of integer post counts in period order.
    """
    return [row["post_count"] for row in rows]


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """HN Trend Dashboard batch utilities."""


@cli.command("build-cache")
def build_cache() -> None:
    """Pre-compute trending keyword data and populate the cache store.

    Queries DuckDB for each keyword across all configured periods,
    computes trending metrics, and stores the results in the SQLite
    CacheStore.  Also updates global stats and batch metadata.
    """
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.dev.ConsoleRenderer(),
        ]
    )
    log = structlog.get_logger("batch.build_cache")

    log.info("batch.start", periods=list(PERIODS.keys()), keyword_count=len(KEYWORDS))

    cache_store = CacheStore(settings.sqlite_path)
    cache_store.init_db()

    duckdb_client = DuckDBClient(
        extension_dir=settings.duckdb_extension_dir,
        http_timeout_ms=settings.batch_duckdb_http_timeout_ms,
        query_timeout_ms=settings.batch_duckdb_http_timeout_ms,
    )

    parquet_path = settings.hn_parquet_path
    reference_year = datetime.datetime.now(tz=datetime.timezone.utc).year

    trending_30d: list[dict[str, Any]] = []

    for period in PERIODS:
        log.info("period.start", period=period)

        cur_start, cur_end, prev_start, prev_end = _year_ranges_for_period(
            period, reference_year
        )

        current_counts: dict[str, int] = {}
        previous_counts: dict[str, int] = {}
        sparklines: dict[str, list[int]] = {}

        for keyword in KEYWORDS:
            log.debug("keyword.query", period=period, keyword=keyword)
            try:
                cur_rows = duckdb_client.search_keyword(
                    parquet_path,
                    keyword,
                    granularity="yearly",
                    start_year=cur_start,
                    end_year=cur_end,
                )
                prev_rows = duckdb_client.search_keyword(
                    parquet_path,
                    keyword,
                    granularity="yearly",
                    start_year=prev_start,
                    end_year=prev_end,
                )
            except Exception as exc:
                log.warning(
                    "keyword.query_failed",
                    period=period,
                    keyword=keyword,
                    error=str(exc),
                )
                continue

            current_counts[keyword] = _sum_counts(cur_rows)
            previous_counts[keyword] = _sum_counts(prev_rows)
            sparklines[keyword] = _build_sparkline(cur_rows)

        trending = compute_trending_from_counts(
            current=current_counts,
            previous=previous_counts,
            sparklines=sparklines,
        )

        cache_store.set_trending(period, trending)
        log.info("period.done", period=period, trending_count=len(trending))

        if period == "30d":
            trending_30d = trending

    # ------------------------------------------------------------------
    # Compute and store global stats
    # ------------------------------------------------------------------
    trending_up_count = sum(1 for t in trending_30d if t["direction"] == "up")
    top_keyword = trending_30d[0]["keyword"] if trending_30d else ""

    total_posts: int | None = None
    try:
        conn = duckdb_client._create_connection()
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM read_parquet(?) WHERE type = 1",
                [parquet_path],
            ).fetchone()
            if row is not None:
                total_posts = int(row[0])
        finally:
            conn.close()
    except Exception as exc:
        log.warning("stats.total_posts_failed", error=str(exc))

    data_since = "2006"

    stats: dict[str, str] = {
        "trending_up_count": str(trending_up_count),
        "top_keyword": top_keyword,
        "data_since": data_since,
    }
    if total_posts is not None:
        stats["total_posts"] = str(total_posts)

    cache_store.set_stats(stats)

    # ------------------------------------------------------------------
    # Metadata: record batch completion timestamp
    # ------------------------------------------------------------------
    last_batch_at = datetime.datetime.now(tz=datetime.timezone.utc).isoformat()
    cache_store.set_metadata("last_batch_at", last_batch_at)

    # ------------------------------------------------------------------
    # Housekeeping
    # ------------------------------------------------------------------
    deleted = cache_store.cleanup_expired()
    log.info("cleanup.done", expired_rows_deleted=deleted)

    cache_store.close()

    log.info("batch.done", last_batch_at=last_batch_at)


def main() -> None:
    """Entry point for ``python -m hn_dashboard.batch.cli``."""
    cli()


if __name__ == "__main__":
    main()
