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
