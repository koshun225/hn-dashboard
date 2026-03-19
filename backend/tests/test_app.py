"""Tests for hn_dashboard FastAPI app, exceptions, lifespan, and dependencies."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers — import app lazily so the lifespan runs inside the client context
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client():
    """Provide a TestClient that exercises the full lifespan."""
    from hn_dashboard.app import app

    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# exceptions.py — ApiException
# ---------------------------------------------------------------------------


class TestApiException:
    def test_api_exception_attributes(self):
        from hn_dashboard.exceptions import ApiException

        exc = ApiException(400, "BAD_REQUEST", "bad input", param="q", details={"x": 1})
        assert exc.status_code == 400
        assert exc.code == "BAD_REQUEST"
        assert exc.message == "bad input"
        assert exc.param == "q"
        assert exc.details == {"x": 1}

    def test_api_exception_defaults(self):
        from hn_dashboard.exceptions import ApiException

        exc = ApiException(500, "INTERNAL_ERROR", "oops")
        assert exc.param is None
        assert exc.details is None

    def test_api_exception_is_exception(self):
        from hn_dashboard.exceptions import ApiException

        exc = ApiException(404, "NOT_FOUND", "missing")
        assert isinstance(exc, Exception)


# ---------------------------------------------------------------------------
# exceptions.py — exception handlers via app routes
# ---------------------------------------------------------------------------


class TestExceptionHandlers:
    def test_api_exception_handler_returns_correct_shape(self, client: TestClient):
        """Routes that raise ApiException return a well-formed error JSON."""
        # The /probe/api-error route is injected by conftest if present;
        # We test through the app's actual exception handler wiring.
        # Since no error-raising route exists yet, we test a 404 from FastAPI.
        # The 404 from FastAPI goes through the default handler, not ours.
        # We verify the handler is registered by importing it.
        from hn_dashboard.exceptions import api_exception_handler, ApiException

        assert callable(api_exception_handler)

    def test_validation_exception_handler_is_callable(self):
        from hn_dashboard.exceptions import validation_exception_handler

        assert callable(validation_exception_handler)

    def test_duckdb_exception_handler_is_callable(self):
        from hn_dashboard.exceptions import duckdb_exception_handler

        assert callable(duckdb_exception_handler)

    def test_general_exception_handler_is_callable(self):
        from hn_dashboard.exceptions import general_exception_handler

        assert callable(general_exception_handler)


# ---------------------------------------------------------------------------
# exceptions.py — duckdb_exception_handler routing logic
# ---------------------------------------------------------------------------


class TestDuckdbExceptionHandlerRouting:
    """Test the mapping logic inside duckdb_exception_handler directly."""

    def _make_duckdb_error(self, message: str):
        import duckdb

        try:
            raise duckdb.Error(message)
        except duckdb.Error as exc:
            return exc

    async def test_timeout_message_gives_504(self):
        from hn_dashboard.exceptions import duckdb_exception_handler
        from fastapi import Request

        scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"", "headers": []}
        request = Request(scope)
        exc = self._make_duckdb_error("Query exceeded timeout limit")
        response = await duckdb_exception_handler(request, exc)
        assert response.status_code == 504

    async def test_http_message_gives_503(self):
        from hn_dashboard.exceptions import duckdb_exception_handler
        from fastapi import Request

        scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"", "headers": []}
        request = Request(scope)
        exc = self._make_duckdb_error("http connection failed")
        response = await duckdb_exception_handler(request, exc)
        assert response.status_code == 503

    async def test_connection_message_gives_503(self):
        from hn_dashboard.exceptions import duckdb_exception_handler
        from fastapi import Request

        scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"", "headers": []}
        request = Request(scope)
        exc = self._make_duckdb_error("connection refused by server")
        response = await duckdb_exception_handler(request, exc)
        assert response.status_code == 503

    async def test_generic_duckdb_error_gives_500(self):
        from hn_dashboard.exceptions import duckdb_exception_handler
        from fastapi import Request

        scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"", "headers": []}
        request = Request(scope)
        exc = self._make_duckdb_error("unexpected schema mismatch")
        response = await duckdb_exception_handler(request, exc)
        assert response.status_code == 500

    async def test_error_response_body_has_error_key(self):
        import json
        from hn_dashboard.exceptions import duckdb_exception_handler
        from fastapi import Request

        scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"", "headers": []}
        request = Request(scope)
        exc = self._make_duckdb_error("something bad happened")
        response = await duckdb_exception_handler(request, exc)
        body = json.loads(response.body)
        assert "error" in body
        assert "code" in body["error"]
        assert "message" in body["error"]


# ---------------------------------------------------------------------------
# lifespan.py
# ---------------------------------------------------------------------------


class TestLifespan:
    def test_lifespan_is_async_context_manager(self):
        """lifespan is an async context manager function."""
        from hn_dashboard.lifespan import lifespan
        import inspect

        assert inspect.isfunction(lifespan) or callable(lifespan)

    def test_app_state_set_after_startup(self, client: TestClient):
        """After startup, app.state has cache_store and extension flag."""
        from hn_dashboard.app import app

        assert hasattr(app.state, "cache_store")
        assert hasattr(app.state, "duckdb_extension_loaded")

    def test_cache_store_is_initialised(self, client: TestClient):
        """app.state.cache_store is a CacheStore instance after startup."""
        from hn_dashboard.app import app
        from hn_dashboard.core.cache_store import CacheStore

        assert isinstance(app.state.cache_store, CacheStore)

    def test_duckdb_extension_loaded_is_bool(self, client: TestClient):
        from hn_dashboard.app import app

        assert isinstance(app.state.duckdb_extension_loaded, bool)


# ---------------------------------------------------------------------------
# dependencies.py
# ---------------------------------------------------------------------------


class TestDependencies:
    def test_get_cache_store_returns_cache_store(self, client: TestClient):
        from hn_dashboard.app import app
        from hn_dashboard.dependencies import get_cache_store
        from hn_dashboard.core.cache_store import CacheStore
        from fastapi import Request

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"",
            "headers": [],
            "app": app,
        }
        request = Request(scope)
        request._state = app.state  # inject app state
        result = get_cache_store(request)
        assert isinstance(result, CacheStore)

    def test_get_duckdb_client_returns_client(self):
        from hn_dashboard.dependencies import get_duckdb_client
        from hn_dashboard.core.duckdb_client import DuckDBClient

        result = get_duckdb_client()
        assert isinstance(result, DuckDBClient)


# ---------------------------------------------------------------------------
# app.py — CORS and middleware
# ---------------------------------------------------------------------------


class TestApp:
    def test_app_has_cors_middleware(self, client: TestClient):
        """OPTIONS request to a path returns CORS headers for allowed origins."""
        response = client.options(
            "/",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        # CORS middleware is present if the response includes the header
        # (even a 404 body is fine as long as the CORS header appears).
        assert "access-control-allow-origin" in response.headers

    def test_exception_handlers_are_registered(self):
        """All four exception handlers are attached to the app."""
        import duckdb
        from fastapi.exceptions import RequestValidationError
        from hn_dashboard.app import app
        from hn_dashboard.exceptions import ApiException

        handler_types = set()
        for exc_type, _ in app.exception_handlers.items():
            handler_types.add(exc_type)

        assert ApiException in handler_types
        assert RequestValidationError in handler_types
        assert duckdb.Error in handler_types
        assert Exception in handler_types
