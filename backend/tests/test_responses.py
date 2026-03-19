"""Tests for hn_dashboard.models.responses Pydantic v2 models."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from hn_dashboard.models.responses import (
    ApiErrorDetail,
    ApiErrorResponse,
    ApiMeta,
    HealthDeepResponse,
    HealthResponse,
    SearchData,
    SearchQuery,
    SearchResponse,
    SearchResult,
    SearchSeries,
    StatsData,
    StatsResponse,
    TrendingData,
    TrendingKeyword,
    TrendingQuery,
    TrendingResponse,
)


# ---------------------------------------------------------------------------
# ApiMeta
# ---------------------------------------------------------------------------


class TestApiMeta:
    def test_minimal_construction(self):
        meta = ApiMeta(
            generated_at="2024-01-01T00:00:00Z",
            data_updated_at="2024-01-01T00:00:00Z",
            cache_hit=False,
            stale_fallback=False,
            query_duration_ms=10,
        )
        assert meta.cache_hit is False
        assert meta.warning is None

    def test_with_warning(self):
        meta = ApiMeta(
            generated_at="2024-01-01T00:00:00Z",
            data_updated_at="2024-01-01T00:00:00Z",
            cache_hit=True,
            stale_fallback=True,
            query_duration_ms=5,
            warning="upstream unavailable",
        )
        assert meta.warning == "upstream unavailable"

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            ApiMeta(
                data_updated_at="2024-01-01T00:00:00Z",
                cache_hit=False,
                stale_fallback=False,
                query_duration_ms=10,
            )


# ---------------------------------------------------------------------------
# ApiErrorDetail and ApiErrorResponse
# ---------------------------------------------------------------------------


class TestApiErrorDetail:
    def test_minimal(self):
        detail = ApiErrorDetail(code="NOT_FOUND", message="Resource not found")
        assert detail.param is None
        assert detail.details is None

    def test_full(self):
        detail = ApiErrorDetail(
            code="INVALID_PARAM",
            message="Bad keyword",
            param="keyword",
            details={"max_length": 100},
        )
        assert detail.param == "keyword"
        assert detail.details == {"max_length": 100}


class TestApiErrorResponse:
    def test_wraps_detail(self):
        detail = ApiErrorDetail(code="ERR", message="oops")
        resp = ApiErrorResponse(error=detail)
        assert resp.error.code == "ERR"

    def test_missing_error_raises(self):
        with pytest.raises(ValidationError):
            ApiErrorResponse()


# ---------------------------------------------------------------------------
# TrendingKeyword
# ---------------------------------------------------------------------------


class TestTrendingKeyword:
    def test_full_construction(self):
        kw = TrendingKeyword(
            keyword="rust",
            post_count=100,
            change_pct=25.5,
            direction="up",
            sparkline=[1, 2, 3],
        )
        assert kw.keyword == "rust"
        assert kw.change_pct == 25.5
        assert kw.sparkline == [1, 2, 3]

    def test_change_pct_none(self):
        kw = TrendingKeyword(
            keyword="python",
            post_count=50,
            change_pct=None,
            direction="stable",
            sparkline=[],
        )
        assert kw.change_pct is None

    def test_sparkline_defaults_to_empty_list(self):
        kw = TrendingKeyword(
            keyword="go",
            post_count=10,
            change_pct=0.0,
            direction="stable",
            sparkline=[],
        )
        assert kw.sparkline == []

    def test_missing_keyword_raises(self):
        with pytest.raises(ValidationError):
            TrendingKeyword(post_count=10, direction="up", sparkline=[])


# ---------------------------------------------------------------------------
# TrendingQuery and TrendingData
# ---------------------------------------------------------------------------


class TestTrendingQuery:
    def test_construction(self):
        q = TrendingQuery(period="week")
        assert q.period == "week"


class TestTrendingData:
    def test_construction(self):
        kw = TrendingKeyword(
            keyword="rust",
            post_count=10,
            change_pct=5.0,
            direction="up",
            sparkline=[1, 2],
        )
        query = TrendingQuery(period="week")
        data = TrendingData(keywords=[kw], query=query)
        assert len(data.keywords) == 1
        assert data.query.period == "week"


# ---------------------------------------------------------------------------
# TrendingResponse
# ---------------------------------------------------------------------------


class TestTrendingResponse:
    def test_construction(self):
        meta = ApiMeta(
            generated_at="2024-01-01T00:00:00Z",
            data_updated_at="2024-01-01T00:00:00Z",
            cache_hit=True,
            stale_fallback=False,
            query_duration_ms=3,
        )
        data = TrendingData(
            keywords=[
                TrendingKeyword(
                    keyword="rust",
                    post_count=10,
                    change_pct=5.0,
                    direction="up",
                    sparkline=[],
                )
            ],
            query=TrendingQuery(period="week"),
        )
        resp = TrendingResponse(data=data, meta=meta)
        assert resp.data.query.period == "week"
        assert resp.meta.cache_hit is True


# ---------------------------------------------------------------------------
# StatsData and StatsResponse
# ---------------------------------------------------------------------------


class TestStatsData:
    def test_all_none(self):
        sd = StatsData()
        assert sd.total_posts is None
        assert sd.trending_up_count is None
        assert sd.top_keyword is None
        assert sd.data_since is None

    def test_full_construction(self):
        sd = StatsData(
            total_posts=1_000_000,
            trending_up_count=12,
            top_keyword="python",
            data_since=2006,
        )
        assert sd.total_posts == 1_000_000
        assert sd.data_since == 2006

    def test_total_posts_must_be_int_or_none(self):
        with pytest.raises(ValidationError):
            StatsData(total_posts="not_an_int")


class TestStatsResponse:
    def test_construction(self):
        meta = ApiMeta(
            generated_at="2024-01-01T00:00:00Z",
            data_updated_at="2024-01-01T00:00:00Z",
            cache_hit=False,
            stale_fallback=False,
            query_duration_ms=1,
        )
        resp = StatsResponse(data=StatsData(total_posts=42), meta=meta)
        assert resp.data.total_posts == 42


# ---------------------------------------------------------------------------
# SearchSeries, SearchResult, SearchQuery, SearchData, SearchResponse
# ---------------------------------------------------------------------------


class TestSearchSeries:
    def test_construction(self):
        s = SearchSeries(period="2024-01", post_count=50, avg_score=4.2)
        assert s.period == "2024-01"
        assert s.avg_score == 4.2


class TestSearchResult:
    def test_construction(self):
        series = [SearchSeries(period="2024-01", post_count=5, avg_score=3.0)]
        r = SearchResult(keyword="python", series=series)
        assert r.keyword == "python"
        assert len(r.series) == 1


class TestSearchQuery:
    def test_construction(self):
        q = SearchQuery(
            keywords=["python", "rust"],
            start_year=2020,
            end_year=2024,
            granularity="monthly",
        )
        assert q.keywords == ["python", "rust"]
        assert q.granularity == "monthly"


class TestSearchData:
    def test_construction(self):
        result = SearchResult(
            keyword="rust",
            series=[SearchSeries(period="2024-Q1", post_count=10, avg_score=5.0)],
        )
        query = SearchQuery(
            keywords=["rust"],
            start_year=2020,
            end_year=2024,
            granularity="quarterly",
        )
        data = SearchData(results=[result], query=query)
        assert len(data.results) == 1
        assert data.query.granularity == "quarterly"


class TestSearchResponse:
    def test_construction(self):
        meta = ApiMeta(
            generated_at="2024-01-01T00:00:00Z",
            data_updated_at="2024-01-01T00:00:00Z",
            cache_hit=False,
            stale_fallback=False,
            query_duration_ms=20,
        )
        data = SearchData(
            results=[
                SearchResult(
                    keyword="go",
                    series=[SearchSeries(period="2024-01", post_count=3, avg_score=2.0)],
                )
            ],
            query=SearchQuery(
                keywords=["go"],
                start_year=2020,
                end_year=2024,
                granularity="monthly",
            ),
        )
        resp = SearchResponse(data=data, meta=meta)
        assert resp.data.results[0].keyword == "go"


# ---------------------------------------------------------------------------
# HealthResponse
# ---------------------------------------------------------------------------


class TestHealthResponse:
    def test_minimal(self):
        h = HealthResponse(
            status="ok",
            duckdb_extension_loaded=True,
            sqlite="ok",
        )
        assert h.last_batch_at is None

    def test_with_last_batch_at(self):
        h = HealthResponse(
            status="ok",
            duckdb_extension_loaded=True,
            sqlite="ok",
            last_batch_at="2024-01-01T00:00:00Z",
        )
        assert h.last_batch_at == "2024-01-01T00:00:00Z"

    def test_missing_required_raises(self):
        with pytest.raises(ValidationError):
            HealthResponse(duckdb_extension_loaded=True, sqlite="ok")


# ---------------------------------------------------------------------------
# HealthDeepResponse
# ---------------------------------------------------------------------------


class TestHealthDeepResponse:
    def test_ok_construction(self):
        h = HealthDeepResponse(
            status="ok",
            duckdb_remote_query="available",
            query_duration_ms=150,
        )
        assert h.error is None
        assert h.query_duration_ms == 150

    def test_error_construction(self):
        h = HealthDeepResponse(
            status="degraded",
            duckdb_remote_query="unavailable",
            query_duration_ms=None,
            error="connection refused",
        )
        assert h.error == "connection refused"
        assert h.query_duration_ms is None

    def test_missing_required_raises(self):
        with pytest.raises(ValidationError):
            HealthDeepResponse(duckdb_remote_query="available")


# ---------------------------------------------------------------------------
# JSON serialisation round-trips
# ---------------------------------------------------------------------------


class TestJsonRoundTrips:
    def test_trending_response_json(self):
        meta = ApiMeta(
            generated_at="2024-01-01T00:00:00Z",
            data_updated_at="2024-01-01T00:00:00Z",
            cache_hit=False,
            stale_fallback=False,
            query_duration_ms=5,
        )
        resp = TrendingResponse(
            data=TrendingData(
                keywords=[
                    TrendingKeyword(
                        keyword="rust",
                        post_count=1,
                        change_pct=None,
                        direction="stable",
                        sparkline=[10, 20],
                    )
                ],
                query=TrendingQuery(period="week"),
            ),
            meta=meta,
        )
        payload = resp.model_dump()
        assert payload["data"]["keywords"][0]["sparkline"] == [10, 20]
        assert payload["data"]["keywords"][0]["change_pct"] is None

    def test_error_response_json(self):
        resp = ApiErrorResponse(
            error=ApiErrorDetail(code="TOO_LONG", message="keyword exceeds 100 chars")
        )
        payload = resp.model_dump()
        assert payload["error"]["code"] == "TOO_LONG"
        assert payload["error"]["param"] is None
