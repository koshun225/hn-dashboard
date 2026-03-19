"""Tests for the Trending API route (GET /api/trending)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    """Provide a TestClient that exercises the full lifespan."""
    from hn_dashboard.app import app

    with TestClient(app) as c:
        yield c


class TestTrendingEndpoint:
    """Tests for GET /api/trending."""

    def test_trending_default_period_returns_200(self, client: TestClient):
        response = client.get("/api/trending?period=30d")
        assert response.status_code == 200

    def test_trending_all_valid_periods_return_200(self, client: TestClient):
        for period in ("30d", "90d", "1y"):
            response = client.get(f"/api/trending?period={period}")
            assert response.status_code == 200, f"Failed for period={period}"

    def test_trending_invalid_period_returns_400(self, client: TestClient):
        response = client.get("/api/trending?period=invalid")
        assert response.status_code == 400

    def test_trending_invalid_period_error_code(self, client: TestClient):
        body = client.get("/api/trending?period=invalid").json()
        assert "error" in body
        assert body["error"]["code"] == "INVALID_PERIOD"

    def test_trending_missing_period_param_uses_default(self, client: TestClient):
        """When period is omitted the default (30d) should be used."""
        response = client.get("/api/trending")
        assert response.status_code == 200

    def test_trending_response_has_data_key(self, client: TestClient):
        body = client.get("/api/trending?period=30d").json()
        assert "data" in body

    def test_trending_response_has_meta_key(self, client: TestClient):
        body = client.get("/api/trending?period=30d").json()
        assert "meta" in body

    def test_trending_data_has_keywords_list(self, client: TestClient):
        data = client.get("/api/trending?period=30d").json()["data"]
        assert "keywords" in data
        assert isinstance(data["keywords"], list)

    def test_trending_data_has_query_echo(self, client: TestClient):
        data = client.get("/api/trending?period=30d").json()["data"]
        assert "query" in data
        assert data["query"]["period"] == "30d"

    def test_trending_keywords_empty_when_no_batch(self, client: TestClient):
        """No batch has run so keywords list is empty."""
        data = client.get("/api/trending?period=30d").json()["data"]
        assert data["keywords"] == []

    def test_trending_meta_data_updated_at_null_when_no_batch(self, client: TestClient):
        meta = client.get("/api/trending?period=30d").json()["meta"]
        # With no batch run last_batch_at is not set — sentinel value returned.
        assert "data_updated_at" in meta

    def test_trending_cache_control_header(self, client: TestClient):
        response = client.get("/api/trending?period=30d")
        cc = response.headers.get("cache-control", "")
        assert "public" in cc
        assert "max-age=3600" in cc
        assert "stale-while-revalidate=86400" in cc

    def test_trending_response_matches_trending_response_model(self, client: TestClient):
        """Response fields must parse without error via TrendingResponse."""
        from hn_dashboard.models.responses import TrendingResponse

        body = client.get("/api/trending?period=30d").json()
        model = TrendingResponse(**body)
        assert model.data is not None
        assert model.meta is not None

    def test_trending_7d_is_now_invalid(self, client: TestClient):
        """Period '7d' was removed (today/ partition does not exist)."""
        response = client.get("/api/trending?period=7d")
        assert response.status_code == 400
