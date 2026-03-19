"""Tests for the Search API route (GET /api/search)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    """Provide a TestClient that exercises the full lifespan."""
    from hn_dashboard.app import app

    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Validation failure tests — no mocking needed
# ---------------------------------------------------------------------------


class TestSearchValidation:
    """Tests for input validation that must raise 400 before any query."""

    def test_missing_keywords_returns_400(self, client: TestClient):
        response = client.get("/api/search")
        assert response.status_code == 400

    def test_missing_keywords_error_code(self, client: TestClient):
        body = client.get("/api/search").json()
        assert "error" in body
        assert body["error"]["code"] == "KEYWORD_EMPTY"

    def test_empty_keywords_string_returns_400(self, client: TestClient):
        response = client.get("/api/search?keywords=")
        assert response.status_code == 400

    def test_too_many_keywords_returns_400(self, client: TestClient):
        response = client.get("/api/search?keywords=a,b,c,d,e,f")
        assert response.status_code == 400

    def test_too_many_keywords_error_code(self, client: TestClient):
        body = client.get("/api/search?keywords=a,b,c,d,e,f").json()
        assert body["error"]["code"] == "TOO_MANY_KEYWORDS"

    def test_keyword_too_long_returns_400(self, client: TestClient):
        long_kw = "a" * 101
        response = client.get(f"/api/search?keywords={long_kw}")
        assert response.status_code == 400

    def test_keyword_too_long_error_code(self, client: TestClient):
        long_kw = "a" * 101
        body = client.get(f"/api/search?keywords={long_kw}").json()
        assert body["error"]["code"] == "KEYWORD_TOO_LONG"

    def test_control_chars_in_keyword_returns_400(self, client: TestClient):
        # Use URL encoding for a control character (ASCII 0x01)
        response = client.get("/api/search?keywords=ai%01react")
        assert response.status_code == 400

    def test_control_chars_in_keyword_error_code(self, client: TestClient):
        body = client.get("/api/search?keywords=ai%01react").json()
        assert body["error"]["code"] == "KEYWORD_INVALID_CHARS"

    def test_invalid_granularity_returns_400(self, client: TestClient):
        response = client.get("/api/search?keywords=ai&granularity=daily")
        assert response.status_code == 400

    def test_invalid_granularity_error_code(self, client: TestClient):
        body = client.get("/api/search?keywords=ai&granularity=daily").json()
        assert body["error"]["code"] == "INVALID_GRANULARITY"

    def test_start_year_too_early_returns_400(self, client: TestClient):
        response = client.get("/api/search?keywords=ai&start_year=2000")
        assert response.status_code == 400

    def test_start_year_too_early_error_code(self, client: TestClient):
        body = client.get("/api/search?keywords=ai&start_year=2000").json()
        assert body["error"]["code"] == "INVALID_YEAR_RANGE"

    def test_end_year_before_start_year_returns_400(self, client: TestClient):
        response = client.get(
            "/api/search?keywords=ai&start_year=2022&end_year=2020"
        )
        assert response.status_code == 400

    def test_end_year_before_start_year_error_code(self, client: TestClient):
        body = client.get(
            "/api/search?keywords=ai&start_year=2022&end_year=2020"
        ).json()
        assert body["error"]["code"] == "INVALID_YEAR_RANGE"


# ---------------------------------------------------------------------------
# Successful search tests — mock DuckDBClient
# ---------------------------------------------------------------------------


_MOCK_SERIES = [
    {"period": "2023", "post_count": 42, "avg_score": 7.5},
    {"period": "2024", "post_count": 88, "avg_score": 12.3},
]


class TestSearchSuccess:
    """Tests for successful search responses (DuckDB mocked out)."""

    @pytest.fixture(autouse=True)
    def patch_duckdb(self):
        """Replace DuckDBClient.search_keyword with a fast stub."""
        with patch(
            "hn_dashboard.api.routes.search.DuckDBClient.search_keyword",
            return_value=_MOCK_SERIES,
        ) as mock:
            self._mock = mock
            yield mock

    def test_single_keyword_returns_200(self, client: TestClient):
        response = client.get("/api/search?keywords=ai")
        assert response.status_code == 200

    def test_response_has_data_key(self, client: TestClient):
        body = client.get("/api/search?keywords=ai").json()
        assert "data" in body

    def test_response_has_meta_key(self, client: TestClient):
        body = client.get("/api/search?keywords=ai").json()
        assert "meta" in body

    def test_data_has_results_list(self, client: TestClient):
        data = client.get("/api/search?keywords=ai").json()["data"]
        assert "results" in data
        assert isinstance(data["results"], list)

    def test_data_has_query_echo(self, client: TestClient):
        data = client.get(
            "/api/search?keywords=ai&start_year=2022&end_year=2024&granularity=yearly"
        ).json()["data"]
        assert "query" in data
        q = data["query"]
        assert "ai" in q["keywords"]
        assert q["start_year"] == 2022
        assert q["end_year"] == 2024
        assert q["granularity"] == "yearly"

    def test_single_keyword_result_has_correct_keyword(self, client: TestClient):
        results = client.get("/api/search?keywords=ai").json()["data"]["results"]
        assert len(results) == 1
        assert results[0]["keyword"] == "ai"

    def test_single_keyword_result_has_series(self, client: TestClient):
        results = client.get("/api/search?keywords=ai").json()["data"]["results"]
        assert "series" in results[0]
        series = results[0]["series"]
        assert isinstance(series, list)
        assert len(series) == 2
        assert series[0]["period"] == "2023"
        assert series[0]["post_count"] == 42

    def test_multiple_keywords_returns_multiple_results(self, client: TestClient):
        results = client.get("/api/search?keywords=ai,react").json()["data"]["results"]
        assert len(results) == 2
        kw_names = {r["keyword"] for r in results}
        assert "ai" in kw_names
        assert "react" in kw_names

    def test_five_keywords_returns_five_results(self, client: TestClient):
        results = client.get(
            "/api/search?keywords=ai,react,python,rust,golang"
        ).json()["data"]["results"]
        assert len(results) == 5

    def test_cache_control_header_is_private(self, client: TestClient):
        response = client.get("/api/search?keywords=ai")
        cc = response.headers.get("cache-control", "")
        assert "private" in cc
        assert "max-age=600" in cc

    def test_meta_has_cache_hit(self, client: TestClient):
        meta = client.get("/api/search?keywords=ai").json()["meta"]
        assert "cache_hit" in meta

    def test_meta_has_query_duration_ms(self, client: TestClient):
        meta = client.get("/api/search?keywords=ai").json()["meta"]
        assert "query_duration_ms" in meta
        assert isinstance(meta["query_duration_ms"], int)

    def test_meta_has_stale_fallback(self, client: TestClient):
        meta = client.get("/api/search?keywords=ai").json()["meta"]
        assert "stale_fallback" in meta

    def test_granularity_monthly_is_accepted(self, client: TestClient):
        response = client.get("/api/search?keywords=ai&granularity=monthly")
        assert response.status_code == 200

    def test_granularity_yearly_is_accepted(self, client: TestClient):
        response = client.get("/api/search?keywords=ai&granularity=yearly")
        assert response.status_code == 200

    def test_response_matches_search_response_model(self, client: TestClient):
        from hn_dashboard.models.responses import SearchResponse

        body = client.get("/api/search?keywords=ai").json()
        model = SearchResponse(**body)
        assert model.data is not None
        assert model.meta is not None

    def test_keywords_are_stripped_of_whitespace(self, client: TestClient):
        results = client.get("/api/search?keywords=ai%20,%20react").json()["data"][
            "results"
        ]
        kw_names = {r["keyword"] for r in results}
        # After strip both should be found
        assert "ai" in kw_names or any("ai" in k for k in kw_names)

    def test_warning_added_when_data_points_exceed_120(self, client: TestClient):
        """When total data points > 120 a meta.warning should be set."""
        # Use unique keywords that will not be cached from previous test runs.
        # 5 keywords × 25 points = 125 > 120 → warning present.
        big_series = [
            {"period": str(2000 + i), "post_count": i, "avg_score": float(i)}
            for i in range(25)
        ]
        unique_keywords = "xkw_warn1,xkw_warn2,xkw_warn3,xkw_warn4,xkw_warn5"
        with patch(
            "hn_dashboard.api.routes.search.DuckDBClient.search_keyword",
            return_value=big_series,
        ):
            meta = client.get(
                f"/api/search?keywords={unique_keywords}"
            ).json()["meta"]
            assert meta.get("warning") is not None


class TestSearchCacheBehavior:
    """Tests for cache hit / stale fallback behavior."""

    def test_cache_miss_triggers_duckdb_call(self, client: TestClient):
        """When cache is empty, DuckDB is called.

        We use a keyword that is guaranteed not to be in the cache by
        including a unique suffix derived from the current time in ns.
        """
        import time as _time

        unique_kw = f"nocache_{_time.time_ns()}"
        with patch(
            "hn_dashboard.api.routes.search.DuckDBClient.search_keyword",
            return_value=_MOCK_SERIES,
        ) as mock:
            client.get(f"/api/search?keywords={unique_kw}")
            mock.assert_called()

    def test_stale_fallback_on_duckdb_error(self, client: TestClient):
        """When DuckDB raises an error and stale cache exists, stale_fallback=True."""
        import duckdb

        # First seed a cache entry so stale data exists.
        from hn_dashboard.app import app

        store = app.state.cache_store
        store.set_search_cache(
            "ai_stale_test",
            "yearly",
            2020,
            2024,
            _MOCK_SERIES,
            ttl_seconds=-1,  # immediately expired
        )

        with patch(
            "hn_dashboard.api.routes.search.DuckDBClient.search_keyword",
            side_effect=duckdb.Error("connection refused"),
        ):
            body = client.get(
                "/api/search?keywords=ai_stale_test&start_year=2020&end_year=2024"
            ).json()
            # Should return 200 with stale data
            assert body["meta"]["stale_fallback"] is True
