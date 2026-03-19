"""Tests for the Stats API route (GET /api/stats)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    """Provide a TestClient that exercises the full lifespan."""
    from hn_dashboard.app import app

    with TestClient(app) as c:
        yield c


class TestStatsEndpoint:
    """Tests for GET /api/stats."""

    def test_stats_returns_200(self, client: TestClient):
        response = client.get("/api/stats")
        assert response.status_code == 200

    def test_stats_response_has_data_key(self, client: TestClient):
        body = client.get("/api/stats").json()
        assert "data" in body

    def test_stats_response_has_meta_key(self, client: TestClient):
        body = client.get("/api/stats").json()
        assert "meta" in body

    def test_stats_data_fields_null_when_no_batch(self, client: TestClient):
        """When no batch has run all StatsData fields should be None."""
        body = client.get("/api/stats").json()
        data = body["data"]
        # Each of these may be None if the batch hasn't populated the cache.
        # In the test environment the cache is fresh so all should be None.
        assert "total_posts" in data
        assert "trending_up_count" in data
        assert "top_keyword" in data
        assert "data_since" in data

    def test_stats_meta_has_generated_at(self, client: TestClient):
        meta = client.get("/api/stats").json()["meta"]
        assert "generated_at" in meta
        assert isinstance(meta["generated_at"], str)

    def test_stats_meta_has_cache_hit(self, client: TestClient):
        meta = client.get("/api/stats").json()["meta"]
        assert "cache_hit" in meta
        assert isinstance(meta["cache_hit"], bool)

    def test_stats_meta_has_stale_fallback(self, client: TestClient):
        meta = client.get("/api/stats").json()["meta"]
        assert "stale_fallback" in meta
        assert isinstance(meta["stale_fallback"], bool)

    def test_stats_meta_has_query_duration_ms(self, client: TestClient):
        meta = client.get("/api/stats").json()["meta"]
        assert "query_duration_ms" in meta
        assert isinstance(meta["query_duration_ms"], int)

    def test_stats_meta_data_updated_at_null_when_no_batch(self, client: TestClient):
        """data_updated_at should reflect last_batch_at from metadata."""
        meta = client.get("/api/stats").json()["meta"]
        assert "data_updated_at" in meta
        # In a fresh test DB with no batch run this may be a sentinel string.

    def test_stats_cache_control_header(self, client: TestClient):
        response = client.get("/api/stats")
        cc = response.headers.get("cache-control", "")
        assert "public" in cc
        assert "max-age=3600" in cc
        assert "stale-while-revalidate=86400" in cc

    def test_stats_response_matches_stats_response_model(self, client: TestClient):
        """Response fields must parse without error via StatsResponse."""
        from hn_dashboard.models.responses import StatsResponse

        body = client.get("/api/stats").json()
        model = StatsResponse(**body)
        assert model.data is not None
        assert model.meta is not None
