"""Shared pytest fixtures for the HN Dashboard backend test suite."""

import pytest

from hn_dashboard.core.cache_store import CacheStore


@pytest.fixture
def cache_store(tmp_path):
    """Provide an initialised CacheStore backed by a temporary SQLite file."""
    db_path = tmp_path / "test_cache.db"
    store = CacheStore(db_path)
    store.init_db()
    return store


@pytest.fixture(autouse=True, scope="session")
def disable_rate_limiter():
    """Disable the slowapi rate limiter for the entire test session.

    The limiter uses an in-process counter keyed on the client IP.  All
    TestClient requests share the same synthetic address ("testclient"), so
    they would exhaust the 10/minute quota within a single test class.
    """
    import hn_dashboard.api.routes.search as search_module

    search_module.limiter.enabled = False
    yield
    search_module.limiter.enabled = True
