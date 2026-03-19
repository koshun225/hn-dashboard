"""Pydantic v2 response models for the HN Dashboard API.

All models are used as FastAPI response schemas and for internal
serialisation.  Every public field carries a type annotation; optional
fields default to ``None``.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Shared / meta models
# ---------------------------------------------------------------------------


class ApiMeta(BaseModel):
    """Metadata attached to every successful API response.

    Attributes:
        generated_at: ISO-8601 timestamp of when the response was built.
        data_updated_at: ISO-8601 timestamp of the underlying dataset.
        cache_hit: Whether the result was served from the SQLite cache.
        stale_fallback: Whether an expired cache entry was used due to
            an upstream failure.
        query_duration_ms: Wall-clock time for the request in ms.
        warning: Optional human-readable warning message.
    """

    generated_at: str
    data_updated_at: str | None = None
    cache_hit: bool
    stale_fallback: bool
    query_duration_ms: int
    warning: str | None = None


class ApiErrorDetail(BaseModel):
    """Structured error payload embedded in :class:`ApiErrorResponse`.

    Attributes:
        code: Machine-readable error code (e.g. ``"INVALID_KEYWORD"``).
        message: Human-readable description.
        param: Name of the request parameter that caused the error, if
            applicable.
        details: Arbitrary extra context (e.g. constraint values).
    """

    code: str
    message: str
    param: str | None = None
    details: dict[str, Any] | None = None


class ApiErrorResponse(BaseModel):
    """Top-level error envelope returned for 4xx / 5xx responses.

    Attributes:
        error: Structured error detail.
    """

    error: ApiErrorDetail


# ---------------------------------------------------------------------------
# Trending endpoint models
# ---------------------------------------------------------------------------


class TrendingKeyword(BaseModel):
    """A single trending keyword with sparkline data.

    Attributes:
        keyword: The keyword string.
        post_count: Total number of posts in the current period.
        change_pct: Percentage change vs. the previous period.  ``None``
            when no baseline is available.
        direction: Trend direction: ``"up"``, ``"down"``, or
            ``"stable"``.
        sparkline: Ordered list of post counts used to render the
            sparkline chart.
    """

    keyword: str
    post_count: int
    change_pct: float | None = None
    direction: str
    sparkline: list[int] = []


class TrendingQuery(BaseModel):
    """Query parameters echoed back in a trending response.

    Attributes:
        period: The requested period identifier (e.g. ``"week"``).
    """

    period: str


class TrendingData(BaseModel):
    """Data payload of a trending response.

    Attributes:
        keywords: Ordered list of trending keyword entries.
        query: Echo of the original request parameters.
    """

    keywords: list[TrendingKeyword]
    query: TrendingQuery


class TrendingResponse(BaseModel):
    """Top-level envelope for ``GET /trending``.

    Attributes:
        data: Trending keyword list and query echo.
        meta: Response metadata.
    """

    data: TrendingData
    meta: ApiMeta


# ---------------------------------------------------------------------------
# Stats endpoint models
# ---------------------------------------------------------------------------


class StatsData(BaseModel):
    """Aggregated dashboard statistics.

    All fields are optional because the batch job may not have run yet.

    Attributes:
        total_posts: Total HN posts ingested.
        trending_up_count: Number of keywords trending upward this week.
        top_keyword: The single most active keyword this week.
        data_since: Earliest year present in the dataset.
    """

    total_posts: int | None = None
    trending_up_count: int | None = None
    top_keyword: str | None = None
    data_since: int | None = None


class StatsResponse(BaseModel):
    """Top-level envelope for ``GET /stats``.

    Attributes:
        data: Aggregated statistics payload.
        meta: Response metadata.
    """

    data: StatsData
    meta: ApiMeta


# ---------------------------------------------------------------------------
# Search endpoint models
# ---------------------------------------------------------------------------


class SearchSeries(BaseModel):
    """A single time-bucket of search result data.

    Attributes:
        period: Period label (e.g. ``"2024-01"`` or ``"2024-Q1"``).
        post_count: Number of matching posts in this bucket.
        avg_score: Mean HN score of matching posts.
    """

    period: str
    post_count: int
    avg_score: float


class SearchResult(BaseModel):
    """Time-series data for a single keyword.

    Attributes:
        keyword: The searched keyword.
        series: Ordered list of time-bucket data points.
    """

    keyword: str
    series: list[SearchSeries]


class SearchQuery(BaseModel):
    """Query parameters echoed back in a search response.

    Attributes:
        keywords: List of keywords that were searched.
        start_year: Inclusive start year.
        end_year: Inclusive end year.
        granularity: Time granularity (e.g. ``"monthly"``).
    """

    keywords: list[str]
    start_year: int
    end_year: int
    granularity: str


class SearchData(BaseModel):
    """Data payload of a search response.

    Attributes:
        results: Per-keyword time-series results.
        query: Echo of the original request parameters.
    """

    results: list[SearchResult]
    query: SearchQuery


class SearchResponse(BaseModel):
    """Top-level envelope for ``GET /search``.

    Attributes:
        data: Search results and query echo.
        meta: Response metadata.
    """

    data: SearchData
    meta: ApiMeta


# ---------------------------------------------------------------------------
# Health endpoint models
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """Response for the shallow health check (``GET /health``).

    Attributes:
        status: Overall service status string (e.g. ``"ok"``).
        duckdb_extension_loaded: Whether the DuckDB httpfs extension
            is loaded and ready.
        sqlite: SQLite availability string (e.g. ``"ok"``).
        last_batch_at: ISO-8601 timestamp of the last successful batch
            run, or ``None`` if no batch has run.
    """

    status: str
    duckdb_extension_loaded: bool
    sqlite: str
    last_batch_at: str | None = None


class HealthDeepResponse(BaseModel):
    """Response for the deep health check (``GET /health/deep``).

    Attempts a live DuckDB remote query and reports timing.

    Attributes:
        status: Overall status (``"ok"`` or ``"degraded"``).
        duckdb_remote_query: Availability string for the remote DuckDB
            query (``"available"`` or ``"unavailable"``).
        query_duration_ms: Measured query latency in ms, or ``None`` on
            failure.
        error: Error message if the query failed, otherwise ``None``.
    """

    status: str
    duckdb_remote_query: str
    query_duration_ms: int | None = None
    error: str | None = None
