"""Tests for the Health API routes (GET /api/health and GET /api/health/deep)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    """Provide a TestClient that exercises the full lifespan."""
    from hn_dashboard.app import app

    with TestClient(app) as c:
        yield c


class TestHealthEndpoint:
    """Tests for GET /api/health (shallow health check)."""

    def test_health_returns_200(self, client: TestClient):
        response = client.get("/api/health")
        assert response.status_code == 200

    def test_health_response_has_status_field(self, client: TestClient):
        data = client.get("/api/health").json()
        assert "status" in data
        assert isinstance(data["status"], str)

    def test_health_response_has_duckdb_extension_loaded(self, client: TestClient):
        data = client.get("/api/health").json()
        assert "duckdb_extension_loaded" in data
        assert isinstance(data["duckdb_extension_loaded"], bool)

    def test_health_response_has_sqlite_field(self, client: TestClient):
        data = client.get("/api/health").json()
        assert "sqlite" in data
        assert isinstance(data["sqlite"], str)

    def test_health_response_has_last_batch_at_field(self, client: TestClient):
        # last_batch_at may be None if no batch has run
        data = client.get("/api/health").json()
        assert "last_batch_at" in data

    def test_health_no_cache_header(self, client: TestClient):
        response = client.get("/api/health")
        cache_control = response.headers.get("cache-control", "")
        assert "no-cache" in cache_control

    def test_health_response_matches_health_response_model(self, client: TestClient):
        """Response fields align with HealthResponse schema."""
        from hn_dashboard.models.responses import HealthResponse

        data = client.get("/api/health").json()
        # Must parse without errors
        model = HealthResponse(**data)
        assert model.status in ("ok", "degraded")

    def test_health_sqlite_is_available_string(self, client: TestClient):
        """SQLite is available in test environment."""
        data = client.get("/api/health").json()
        assert data["sqlite"] == "available"


class TestHealthDeepEndpoint:
    """Tests for GET /api/health/deep (deep health check).

    NOTE: The deep check makes a live network call to HuggingFace, so it may
    return 503 in environments without network access.  We only assert on
    shape — not on success.
    """

    def test_health_deep_returns_valid_status_code(self, client: TestClient):
        response = client.get("/api/health/deep")
        assert response.status_code in (200, 503)

    def test_health_deep_response_has_status_field(self, client: TestClient):
        data = client.get("/api/health/deep").json()
        assert "status" in data
        assert data["status"] in ("ok", "degraded")

    def test_health_deep_response_has_duckdb_remote_query(self, client: TestClient):
        data = client.get("/api/health/deep").json()
        assert "duckdb_remote_query" in data
        assert data["duckdb_remote_query"] in ("available", "unavailable")

    def test_health_deep_response_has_query_duration_ms(self, client: TestClient):
        data = client.get("/api/health/deep").json()
        assert "query_duration_ms" in data
        # May be None on failure, int on success
        val = data["query_duration_ms"]
        assert val is None or isinstance(val, int)

    def test_health_deep_no_cache_header(self, client: TestClient):
        response = client.get("/api/health/deep")
        cache_control = response.headers.get("cache-control", "")
        assert "no-cache" in cache_control

    def test_health_deep_response_matches_health_deep_response_model(
        self, client: TestClient
    ):
        """Response fields align with HealthDeepResponse schema."""
        from hn_dashboard.models.responses import HealthDeepResponse

        data = client.get("/api/health/deep").json()
        model = HealthDeepResponse(**data)
        assert model.status in ("ok", "degraded")
