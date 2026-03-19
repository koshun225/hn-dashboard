"""Stats API route for the HN Dashboard backend.

Provides ``GET /api/stats`` which returns aggregated dashboard statistics
read directly from the SQLite cache populated by the batch job.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.dependencies import get_cache_store
from hn_dashboard.models.responses import ApiMeta, StatsData, StatsResponse

router = APIRouter(prefix="/api")

_CACHE_CONTROL = "public, max-age=3600, stale-while-revalidate=86400"
_NO_BATCH_SENTINEL = "never"


@router.get("/stats", response_model=StatsResponse)
def get_stats(
    cache_store: CacheStore = Depends(get_cache_store),
) -> JSONResponse:
    """Return aggregated dashboard statistics.

    All data fields are ``None`` when the batch job has not yet run.

    Returns:
        200 with a :class:`~hn_dashboard.models.responses.StatsResponse`
        envelope containing stats data and response metadata.
    """
    t0 = time.monotonic()

    raw_stats = cache_store.get_stats()
    last_batch_at = cache_store.get_metadata("last_batch_at")

    duration_ms = int((time.monotonic() - t0) * 1000)
    generated_at = datetime.now(timezone.utc).isoformat()

    # Parse stats values — all optional; None when batch hasn't run.
    total_posts: int | None = None
    trending_up_count: int | None = None
    top_keyword: str | None = None
    data_since: int | None = None

    if raw_stats:
        if "total_posts" in raw_stats:
            try:
                total_posts = int(raw_stats["total_posts"])
            except (ValueError, TypeError):
                pass
        if "trending_up_count" in raw_stats:
            try:
                trending_up_count = int(raw_stats["trending_up_count"])
            except (ValueError, TypeError):
                pass
        if "top_keyword" in raw_stats:
            top_keyword = raw_stats["top_keyword"] or None
        if "data_since" in raw_stats:
            try:
                data_since = int(raw_stats["data_since"])
            except (ValueError, TypeError):
                pass

    body = StatsResponse(
        data=StatsData(
            total_posts=total_posts,
            trending_up_count=trending_up_count,
            top_keyword=top_keyword,
            data_since=data_since,
        ),
        meta=ApiMeta(
            generated_at=generated_at,
            data_updated_at=last_batch_at or _NO_BATCH_SENTINEL,
            cache_hit=bool(raw_stats),
            stale_fallback=False,
            query_duration_ms=duration_ms,
        ),
    )
    return JSONResponse(
        content=body.model_dump(),
        status_code=200,
        headers={"Cache-Control": _CACHE_CONTROL},
    )
