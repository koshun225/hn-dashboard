"""Tests for hn_dashboard.core.cache_store.CacheStore."""

import time

import pytest

from hn_dashboard.core.cache_store import CacheStore


# ---------------------------------------------------------------------------
# Table creation and WAL mode
# ---------------------------------------------------------------------------


class TestInitDb:
    def test_tables_created(self, cache_store: CacheStore, tmp_path):
        """All required tables exist after init_db()."""
        import sqlite3

        conn = sqlite3.connect(tmp_path / "test_cache.db")
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        conn.close()
        assert {"search_cache", "trending", "stats", "metadata"}.issubset(tables)

    def test_wal_mode(self, cache_store: CacheStore, tmp_path):
        """SQLite journal mode is WAL after init_db()."""
        import sqlite3

        conn = sqlite3.connect(tmp_path / "test_cache.db")
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        assert mode == "wal"

    def test_init_db_idempotent(self, tmp_path):
        """Calling init_db() twice does not raise an error."""
        db_path = tmp_path / "idempotent.db"
        store = CacheStore(db_path)
        store.init_db()
        store.init_db()


# ---------------------------------------------------------------------------
# search_cache
# ---------------------------------------------------------------------------


class TestSearchCache:
    def test_get_miss(self, cache_store: CacheStore):
        result = cache_store.get_search_cache("python", "monthly", 2020, 2024)
        assert result is None

    def test_set_and_get(self, cache_store: CacheStore):
        data = [{"period": "2024-01", "post_count": 42, "avg_score": 3.5}]
        cache_store.set_search_cache("python", "monthly", 2020, 2024, data)
        result = cache_store.get_search_cache("python", "monthly", 2020, 2024)
        assert result == data

    def test_case_insensitive_key(self, cache_store: CacheStore):
        """Keywords are normalised to lowercase before storage and lookup."""
        data = [{"period": "2024-01", "post_count": 10}]
        cache_store.set_search_cache("Python", "monthly", 2020, 2024, data)
        result = cache_store.get_search_cache("PYTHON", "monthly", 2020, 2024)
        assert result == data

    def test_expired_cache_returns_none(self, cache_store: CacheStore):
        data = [{"period": "2024-01", "post_count": 1}]
        cache_store.set_search_cache(
            "rust", "monthly", 2020, 2024, data, ttl_seconds=-1
        )
        result = cache_store.get_search_cache("rust", "monthly", 2020, 2024)
        assert result is None

    def test_different_params_are_independent(self, cache_store: CacheStore):
        data_a = [{"period": "2024-01", "post_count": 1}]
        data_b = [{"period": "2024-Q1", "post_count": 99}]
        cache_store.set_search_cache("go", "monthly", 2020, 2024, data_a)
        cache_store.set_search_cache("go", "quarterly", 2020, 2024, data_b)
        assert cache_store.get_search_cache("go", "monthly", 2020, 2024) == data_a
        assert cache_store.get_search_cache("go", "quarterly", 2020, 2024) == data_b

    def test_overwrite_existing_entry(self, cache_store: CacheStore):
        data_v1 = [{"period": "2024-01", "post_count": 1}]
        data_v2 = [{"period": "2024-01", "post_count": 99}]
        cache_store.set_search_cache("go", "monthly", 2020, 2024, data_v1)
        cache_store.set_search_cache("go", "monthly", 2020, 2024, data_v2)
        assert cache_store.get_search_cache("go", "monthly", 2020, 2024) == data_v2


# ---------------------------------------------------------------------------
# stale fallback
# ---------------------------------------------------------------------------


class TestGetSearchCacheStale:
    def test_stale_returns_expired_data(self, cache_store: CacheStore):
        """Stale getter ignores TTL and returns expired data."""
        data = [{"period": "2024-01", "post_count": 5}]
        cache_store.set_search_cache(
            "rust", "monthly", 2020, 2024, data, ttl_seconds=-1
        )
        result = cache_store.get_search_cache_stale("rust", "monthly", 2020, 2024)
        assert result == data

    def test_stale_miss_returns_none(self, cache_store: CacheStore):
        result = cache_store.get_search_cache_stale("nope", "monthly", 2020, 2024)
        assert result is None

    def test_stale_returns_fresh_data_too(self, cache_store: CacheStore):
        data = [{"period": "2024-01", "post_count": 7}]
        cache_store.set_search_cache("go", "monthly", 2020, 2024, data)
        result = cache_store.get_search_cache_stale("go", "monthly", 2020, 2024)
        assert result == data


# ---------------------------------------------------------------------------
# trending
# ---------------------------------------------------------------------------


class TestTrending:
    def test_get_empty(self, cache_store: CacheStore):
        result = cache_store.get_trending("week")
        assert result == []

    def test_set_and_get(self, cache_store: CacheStore):
        keywords = [
            {
                "keyword": "rust",
                "post_count": 100,
                "change_pct": 25.5,
                "direction": "up",
                "sparkline": [1, 2, 3, 4, 5],
            },
            {
                "keyword": "python",
                "post_count": 200,
                "change_pct": 10.0,
                "direction": "up",
                "sparkline": [5, 6, 7],
            },
        ]
        cache_store.set_trending("week", keywords)
        result = cache_store.get_trending("week")
        assert len(result) == 2
        assert result[0]["keyword"] == "rust"
        assert result[0]["sparkline"] == [1, 2, 3, 4, 5]
        assert result[1]["keyword"] == "python"

    def test_sparkline_is_parsed_list(self, cache_store: CacheStore):
        """sparkline must come back as a Python list, not a JSON string."""
        keywords = [
            {
                "keyword": "go",
                "post_count": 50,
                "change_pct": 5.0,
                "direction": "up",
                "sparkline": [10, 20, 30],
            }
        ]
        cache_store.set_trending("month", keywords)
        result = cache_store.get_trending("month")
        assert isinstance(result[0]["sparkline"], list)

    def test_ordered_by_change_pct_desc(self, cache_store: CacheStore):
        keywords = [
            {
                "keyword": "low",
                "post_count": 10,
                "change_pct": 1.0,
                "direction": "up",
                "sparkline": [],
            },
            {
                "keyword": "high",
                "post_count": 10,
                "change_pct": 99.0,
                "direction": "up",
                "sparkline": [],
            },
            {
                "keyword": "mid",
                "post_count": 10,
                "change_pct": 50.0,
                "direction": "up",
                "sparkline": [],
            },
        ]
        cache_store.set_trending("week", keywords)
        result = cache_store.get_trending("week")
        pcts = [r["change_pct"] for r in result]
        assert pcts == sorted(pcts, reverse=True)

    def test_nulls_last_in_ordering(self, cache_store: CacheStore):
        keywords = [
            {
                "keyword": "has_pct",
                "post_count": 10,
                "change_pct": 5.0,
                "direction": "up",
                "sparkline": [],
            },
            {
                "keyword": "no_pct",
                "post_count": 10,
                "change_pct": None,
                "direction": "stable",
                "sparkline": [],
            },
        ]
        cache_store.set_trending("week", keywords)
        result = cache_store.get_trending("week")
        # The entry with a real change_pct should come before None
        assert result[0]["keyword"] == "has_pct"
        assert result[-1]["keyword"] == "no_pct"

    def test_set_replaces_previous(self, cache_store: CacheStore):
        """A second set_trending for the same period replaces the old data."""
        cache_store.set_trending(
            "week",
            [
                {
                    "keyword": "old",
                    "post_count": 1,
                    "change_pct": 1.0,
                    "direction": "up",
                    "sparkline": [],
                }
            ],
        )
        cache_store.set_trending(
            "week",
            [
                {
                    "keyword": "new",
                    "post_count": 2,
                    "change_pct": 2.0,
                    "direction": "up",
                    "sparkline": [],
                }
            ],
        )
        result = cache_store.get_trending("week")
        assert len(result) == 1
        assert result[0]["keyword"] == "new"

    def test_different_periods_independent(self, cache_store: CacheStore):
        cache_store.set_trending(
            "week",
            [
                {
                    "keyword": "w",
                    "post_count": 1,
                    "change_pct": 1.0,
                    "direction": "up",
                    "sparkline": [],
                }
            ],
        )
        cache_store.set_trending(
            "month",
            [
                {
                    "keyword": "m",
                    "post_count": 2,
                    "change_pct": 2.0,
                    "direction": "up",
                    "sparkline": [],
                }
            ],
        )
        assert cache_store.get_trending("week")[0]["keyword"] == "w"
        assert cache_store.get_trending("month")[0]["keyword"] == "m"


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


class TestStats:
    def test_get_empty(self, cache_store: CacheStore):
        result = cache_store.get_stats()
        assert result == {}

    def test_set_and_get(self, cache_store: CacheStore):
        stats = {"total_posts": "1000000", "top_keyword": "python"}
        cache_store.set_stats(stats)
        result = cache_store.get_stats()
        assert result == stats

    def test_overwrite(self, cache_store: CacheStore):
        cache_store.set_stats({"total_posts": "1"})
        cache_store.set_stats({"total_posts": "2"})
        result = cache_store.get_stats()
        assert result["total_posts"] == "2"

    def test_multiple_keys(self, cache_store: CacheStore):
        stats = {
            "total_posts": "5000",
            "trending_up_count": "12",
            "top_keyword": "rust",
            "data_since": "2006",
        }
        cache_store.set_stats(stats)
        assert cache_store.get_stats() == stats


# ---------------------------------------------------------------------------
# metadata
# ---------------------------------------------------------------------------


class TestMetadata:
    def test_get_missing(self, cache_store: CacheStore):
        assert cache_store.get_metadata("nonexistent_key") is None

    def test_set_and_get(self, cache_store: CacheStore):
        cache_store.set_metadata("last_batch_at", "2024-01-01T00:00:00Z")
        assert cache_store.get_metadata("last_batch_at") == "2024-01-01T00:00:00Z"

    def test_overwrite(self, cache_store: CacheStore):
        cache_store.set_metadata("key", "v1")
        cache_store.set_metadata("key", "v2")
        assert cache_store.get_metadata("key") == "v2"

    def test_multiple_keys(self, cache_store: CacheStore):
        cache_store.set_metadata("a", "1")
        cache_store.set_metadata("b", "2")
        assert cache_store.get_metadata("a") == "1"
        assert cache_store.get_metadata("b") == "2"


# ---------------------------------------------------------------------------
# cleanup_expired
# ---------------------------------------------------------------------------


class TestCleanupExpired:
    def test_removes_expired(self, cache_store: CacheStore):
        data = [{"period": "2024-01", "post_count": 1}]
        cache_store.set_search_cache(
            "expired_kw", "monthly", 2020, 2024, data, ttl_seconds=-1
        )
        cache_store.cleanup_expired()
        assert cache_store.get_search_cache_stale("expired_kw", "monthly", 2020, 2024) is None

    def test_keeps_fresh(self, cache_store: CacheStore):
        data = [{"period": "2024-01", "post_count": 1}]
        cache_store.set_search_cache("fresh_kw", "monthly", 2020, 2024, data)
        cache_store.cleanup_expired()
        assert cache_store.get_search_cache("fresh_kw", "monthly", 2020, 2024) == data

    def test_cleanup_mixed(self, cache_store: CacheStore):
        """Cleanup removes only expired entries and leaves fresh ones intact."""
        data = [{"period": "2024-01", "post_count": 1}]
        cache_store.set_search_cache(
            "stale_kw", "monthly", 2020, 2024, data, ttl_seconds=-1
        )
        cache_store.set_search_cache("live_kw", "monthly", 2020, 2024, data)
        cache_store.cleanup_expired()
        assert cache_store.get_search_cache_stale("stale_kw", "monthly", 2020, 2024) is None
        assert cache_store.get_search_cache("live_kw", "monthly", 2020, 2024) == data
