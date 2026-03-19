"""Search API route for the HN Dashboard backend.

Provides ``GET /api/search`` which queries time-series keyword data from
the HN Parquet dataset, with SQLite-backed caching and stale fallback.
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import duckdb
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient
from hn_dashboard.dependencies import get_cache_store, get_duckdb_client
from hn_dashboard.exceptions import ApiException
from hn_dashboard.models.responses import (
    ApiMeta,
    SearchData,
    SearchQuery,
    SearchResponse,
    SearchResult,
    SearchSeries,
)

router = APIRouter(prefix="/api")

limiter = Limiter(key_func=get_remote_address)

_CACHE_CONTROL = "private, max-age=600"
_VALID_GRANULARITIES = frozenset({"yearly", "monthly"})
_MIN_START_YEAR = 2006
_MAX_KEYWORDS = 5
_MAX_KEYWORD_LEN = 100
_WARNING_THRESHOLD = 120

# A single shared executor to avoid spawning threads per-request.
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="search-worker")


def _has_control_chars(s: str) -> bool:
    """Return True if *s* contains any ASCII control characters (0x00–0x1F)."""
    return any(ord(c) < 0x20 for c in s)


async def _search_single_keyword(
    keyword: str,
    granularity: str,
    start_year: int,
    end_year: int,
    cache_store: CacheStore,
    client: DuckDBClient,
) -> tuple[str, list[dict[str, Any]], bool, bool]:
    """Fetch data for a single keyword, using cache when available.

    Attempts in order:
    1. Fresh cache hit → return immediately.
    2. DuckDB query via thread executor → store result in cache.
    3. On DuckDB error → stale cache fallback.

    Args:
        keyword: The keyword to search for.
        granularity: ``"yearly"`` or ``"monthly"``.
        start_year: Inclusive start year.
        end_year: Inclusive end year.
        cache_store: The shared :class:`~hn_dashboard.core.cache_store.CacheStore`.
        client: A :class:`~hn_dashboard.core.duckdb_client.DuckDBClient` instance.

    Returns:
        A 4-tuple ``(keyword, series_data, cache_hit, stale_fallback)``.
    """
    # 1. Check fresh cache.
    cached = cache_store.get_search_cache(keyword, granularity, start_year, end_year)
    if cached is not None:
        return keyword, cached, True, False

    # 2. Run DuckDB query in thread pool (blocking I/O).
    loop = asyncio.get_running_loop()
    try:
        data: list[dict[str, Any]] = await loop.run_in_executor(
            _executor,
            client.search_keyword,
            settings.hn_parquet_path,
            keyword,
            granularity,
            start_year,
            end_year,
        )
        cache_store.set_search_cache(keyword, granularity, start_year, end_year, data)
        return keyword, data, False, False

    except duckdb.Error:
        # 3. Stale fallback — serve expired cache entry if it exists.
        stale = cache_store.get_search_cache_stale(
            keyword, granularity, start_year, end_year
        )
        if stale is not None:
            return keyword, stale, False, True
        # Re-raise so the outer handler can return a 503.
        raise


@router.get("/search", response_model=SearchResponse)
@limiter.limit("10/minute")
async def search(
    request: Request,
    keywords: str | None = Query(default=None, description="Comma-separated keywords"),
    start_year: int = Query(default=2006, description="Inclusive start year"),
    end_year: int | None = Query(
        default=None, description="Inclusive end year (defaults to current year)"
    ),
    granularity: str = Query(default="yearly", description="yearly or monthly"),
    cache_store: CacheStore = Depends(get_cache_store),
    client: DuckDBClient = Depends(get_duckdb_client),
) -> JSONResponse:
    """Search keyword trend data across the HN dataset.

    Args:
        keywords: Comma-separated list of search terms (required, max 5).
        start_year: Inclusive lower bound (>= 2006).  Defaults to 2006.
        end_year: Inclusive upper bound (>= start_year).
        granularity: ``"yearly"`` (default) or ``"monthly"``.

    Raises:
        :class:`~hn_dashboard.exceptions.ApiException` 400 for any
        validation failure.

    Returns:
        200 with a :class:`~hn_dashboard.models.responses.SearchResponse`
        envelope. ``Cache-Control: private, max-age=600``.
    """
    t0 = time.monotonic()

    # ------------------------------------------------------------------
    # Resolve end_year default dynamically
    # ------------------------------------------------------------------
    current_year = datetime.now(timezone.utc).year
    if end_year is None:
        end_year = current_year

    # ------------------------------------------------------------------
    # Validate: keywords present
    # ------------------------------------------------------------------
    if keywords is None or not keywords.strip():
        raise ApiException(
            status_code=400,
            code="KEYWORD_EMPTY",
            message="The 'keywords' query parameter is required.",
            param="keywords",
        )

    keyword_list = [kw.strip() for kw in keywords.split(",")]
    keyword_list = [kw for kw in keyword_list if kw]  # drop empty tokens

    if not keyword_list:
        raise ApiException(
            status_code=400,
            code="KEYWORD_EMPTY",
            message="At least one non-empty keyword is required.",
            param="keywords",
        )

    # ------------------------------------------------------------------
    # Validate: max keyword count
    # ------------------------------------------------------------------
    if len(keyword_list) > _MAX_KEYWORDS:
        raise ApiException(
            status_code=400,
            code="TOO_MANY_KEYWORDS",
            message=f"A maximum of {_MAX_KEYWORDS} keywords may be requested at once.",
            param="keywords",
            details={"max_keywords": _MAX_KEYWORDS, "received": len(keyword_list)},
        )

    # ------------------------------------------------------------------
    # Validate: individual keyword constraints
    # ------------------------------------------------------------------
    for kw in keyword_list:
        if len(kw) > _MAX_KEYWORD_LEN:
            raise ApiException(
                status_code=400,
                code="KEYWORD_TOO_LONG",
                message=f"Each keyword must be at most {_MAX_KEYWORD_LEN} characters.",
                param="keywords",
                details={"max_length": _MAX_KEYWORD_LEN, "received_length": len(kw)},
            )
        if _has_control_chars(kw):
            raise ApiException(
                status_code=400,
                code="KEYWORD_INVALID_CHARS",
                message="Keywords must not contain control characters.",
                param="keywords",
            )

    # ------------------------------------------------------------------
    # Validate: granularity
    # ------------------------------------------------------------------
    if granularity not in _VALID_GRANULARITIES:
        raise ApiException(
            status_code=400,
            code="INVALID_GRANULARITY",
            message=f"granularity must be one of: {', '.join(sorted(_VALID_GRANULARITIES))}.",
            param="granularity",
            details={"valid_values": sorted(_VALID_GRANULARITIES)},
        )

    # ------------------------------------------------------------------
    # Validate: year range
    # ------------------------------------------------------------------
    if start_year < _MIN_START_YEAR:
        raise ApiException(
            status_code=400,
            code="INVALID_YEAR_RANGE",
            message=f"start_year must be >= {_MIN_START_YEAR}.",
            param="start_year",
            details={"min_start_year": _MIN_START_YEAR},
        )
    if end_year < start_year:
        raise ApiException(
            status_code=400,
            code="INVALID_YEAR_RANGE",
            message="end_year must be >= start_year.",
            param="end_year",
            details={"start_year": start_year, "end_year": end_year},
        )
    if end_year > current_year:
        raise ApiException(
            status_code=400,
            code="INVALID_YEAR_RANGE",
            message=f"end_year must be <= current year ({current_year}).",
            param="end_year",
            details={"max_end_year": current_year, "end_year": end_year},
        )

    # ------------------------------------------------------------------
    # Parallel keyword queries
    # ------------------------------------------------------------------
    tasks = [
        _search_single_keyword(kw, granularity, start_year, end_year, cache_store, client)
        for kw in keyword_list
    ]
    results_raw = await asyncio.gather(*tasks)

    duration_ms = int((time.monotonic() - t0) * 1000)
    generated_at = datetime.now(timezone.utc).isoformat()

    any_cache_hit = any(r[2] for r in results_raw)
    any_stale = any(r[3] for r in results_raw)
    last_batch_at = cache_store.get_metadata("last_batch_at")

    # Build result objects and count total data points for warning check.
    results: list[SearchResult] = []
    total_data_points = 0
    for kw, series_data, _hit, _stale in results_raw:
        series = [
            SearchSeries(
                period=row["period"],
                post_count=int(row["post_count"]),
                avg_score=float(row["avg_score"]),
            )
            for row in series_data
        ]
        total_data_points += len(series)
        results.append(SearchResult(keyword=kw, series=series))

    warning: str | None = None
    if total_data_points > _WARNING_THRESHOLD:
        warning = (
            f"Response contains {total_data_points} data points across "
            f"{len(results)} keywords. Consider narrowing the date range or "
            "reducing the number of keywords."
        )

    body = SearchResponse(
        data=SearchData(
            results=results,
            query=SearchQuery(
                keywords=keyword_list,
                start_year=start_year,
                end_year=end_year,
                granularity=granularity,
            ),
        ),
        meta=ApiMeta(
            generated_at=generated_at,
            data_updated_at=last_batch_at,
            cache_hit=any_cache_hit,
            stale_fallback=any_stale,
            query_duration_ms=duration_ms,
            warning=warning,
        ),
    )
    return JSONResponse(
        content=body.model_dump(),
        status_code=200,
        headers={"Cache-Control": _CACHE_CONTROL},
    )
