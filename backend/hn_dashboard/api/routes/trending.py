"""Trending API route for the HN Dashboard backend.

Provides ``GET /api/trending?period=7d`` which returns pre-computed
trending keyword data for the requested time period.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.dependencies import get_cache_store
from hn_dashboard.exceptions import ApiException
from hn_dashboard.models.responses import (
    ApiMeta,
    TrendingData,
    TrendingKeyword,
    TrendingQuery,
    TrendingResponse,
)

router = APIRouter(prefix="/api")

_CACHE_CONTROL = "public, max-age=3600, stale-while-revalidate=86400"
_VALID_PERIODS = frozenset({"7d", "30d", "90d", "1y"})
_NO_BATCH_SENTINEL = "never"


@router.get("/trending", response_model=TrendingResponse)
def get_trending(
    period: str = Query(default="7d", description="Time period: 7d, 30d, 90d, or 1y"),
    cache_store: CacheStore = Depends(get_cache_store),
) -> JSONResponse:
    """Return trending keywords for the requested period.

    Args:
        period: One of ``7d``, ``30d``, ``90d``, ``1y``.  Defaults to
            ``7d``.

    Raises:
        :class:`~hn_dashboard.exceptions.ApiException` 400 when *period*
            is not one of the recognised identifiers.

    Returns:
        200 with a :class:`~hn_dashboard.models.responses.TrendingResponse`
        envelope. ``keywords`` is an empty list when the batch has not run.
    """
    if period not in _VALID_PERIODS:
        raise ApiException(
            status_code=400,
            code="INVALID_PERIOD",
            message=f"Invalid period '{period}'. Must be one of: {', '.join(sorted(_VALID_PERIODS))}.",
            param="period",
            details={"valid_periods": sorted(_VALID_PERIODS)},
        )

    t0 = time.monotonic()

    raw_keywords = cache_store.get_trending(period)
    last_batch_at = cache_store.get_metadata("last_batch_at")

    duration_ms = int((time.monotonic() - t0) * 1000)
    generated_at = datetime.now(timezone.utc).isoformat()

    keywords = [
        TrendingKeyword(
            keyword=kw["keyword"],
            post_count=kw.get("post_count") or 0,
            change_pct=kw.get("change_pct"),
            direction=kw.get("direction") or "stable",
            sparkline=kw.get("sparkline") or [],
        )
        for kw in raw_keywords
    ]

    body = TrendingResponse(
        data=TrendingData(
            keywords=keywords,
            query=TrendingQuery(period=period),
        ),
        meta=ApiMeta(
            generated_at=generated_at,
            data_updated_at=last_batch_at or _NO_BATCH_SENTINEL,
            cache_hit=bool(raw_keywords),
            stale_fallback=False,
            query_duration_ms=duration_ms,
        ),
    )
    return JSONResponse(
        content=body.model_dump(),
        status_code=200,
        headers={"Cache-Control": _CACHE_CONTROL},
    )
