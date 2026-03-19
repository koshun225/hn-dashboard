# HN Trend Dashboard v2 Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate the Streamlit MVP to a FastAPI + Next.js architecture with auto-trending dashboard and keyword search.

**Architecture:** FastAPI backend serving REST API endpoints (trending, stats, search, health) backed by DuckDB remote queries and SQLite cache. Next.js frontend with ISR dashboard and client-side explore page. Independent CLI batch job for daily trend aggregation.

**Tech Stack:** FastAPI, DuckDB, SQLite, Pydantic v2, click, structlog (backend) / Next.js 14 App Router, shadcn/ui, Recharts, TanStack Query, nuqs v2 (frontend)

**Spec:** `docs/superpowers/specs/2026-03-19-hn-trend-dashboard-v2-design.md`

---

## File Structure

### Backend (`backend/`)

| File | Responsibility |
|---|---|
| `backend/pyproject.toml` | Dependencies + project metadata |
| `backend/app.py` | FastAPI app instance, CORSMiddleware, router registration |
| `backend/hn_dashboard/exceptions.py` | ApiException + exception handlers (avoid circular imports) |
| `backend/hn_dashboard/__init__.py` | Package marker |
| `backend/hn_dashboard/config.py` | Pydantic BaseSettings (sqlite_path, cors_origins, timeouts) |
| `backend/hn_dashboard/lifespan.py` | App startup/shutdown (httpfs preinstall, SQLite WAL init) |
| `backend/hn_dashboard/dependencies.py` | FastAPI Depends (DuckDB connection factory) |
| `backend/hn_dashboard/core/keyword_utils.py` | `escape_like`, `STOPWORDS`, keyword normalization |
| `backend/hn_dashboard/core/cache_store.py` | SQLite read/write, TTL check, schema init |
| `backend/hn_dashboard/core/duckdb_client.py` | DuckDB query execution (search, trending aggregation) |
| `backend/hn_dashboard/api/__init__.py` | Package marker |
| `backend/hn_dashboard/api/routes/health.py` | `GET /api/health`, `GET /api/health/deep` |
| `backend/hn_dashboard/api/routes/stats.py` | `GET /api/stats` |
| `backend/hn_dashboard/api/routes/trending.py` | `GET /api/trending` |
| `backend/hn_dashboard/api/routes/search.py` | `GET /api/search` |
| `backend/hn_dashboard/models/responses.py` | Pydantic response models (ApiMeta, TrendingKeyword, etc.) |
| `backend/hn_dashboard/batch/builder.py` | Trending aggregation logic + SQLite transaction |
| `backend/hn_dashboard/batch/cli.py` | click CLI entry point |
| `backend/tests/conftest.py` | Shared fixtures (in-memory SQLite, test Parquet) |
| `backend/tests/test_keyword_utils.py` | Tests for escape_like, stopwords, normalization |
| `backend/tests/test_cache_store.py` | Tests for SQLite cache operations |
| `backend/tests/test_duckdb_client.py` | Tests for DuckDB query logic (local Parquet) |
| `backend/tests/test_api_health.py` | Tests for health endpoints |
| `backend/tests/test_api_stats.py` | Tests for stats endpoint |
| `backend/tests/test_api_trending.py` | Tests for trending endpoint |
| `backend/tests/test_api_search.py` | Tests for search endpoint |
| `backend/tests/test_batch_builder.py` | Tests for batch aggregation logic |

### Frontend (`frontend/`)

| File | Responsibility |
|---|---|
| `frontend/package.json` | Dependencies |
| `frontend/next.config.ts` | Next.js config (rewrites for API proxy in dev) |
| `frontend/tailwind.config.ts` | Tailwind + dark theme colors |
| `frontend/app/layout.tsx` | Root layout (NuqsAdapter, fonts, metadata) |
| `frontend/app/globals.css` | Global styles + shadcn/ui CSS variables |
| `frontend/app/(dashboard)/page.tsx` | Dashboard ISR page (data fetch + Suspense) |
| `frontend/app/(dashboard)/loading.tsx` | Dashboard skeleton |
| `frontend/app/(dashboard)/_components/StatsBar.tsx` | Stats summary cards (Server Component) |
| `frontend/app/(dashboard)/_components/TrendingTable.tsx` | Trending rankings ("use client", period tabs) |
| `frontend/app/explore/page.tsx` | Explore page shell (generateMetadata) |
| `frontend/app/explore/_components/SearchForm.tsx` | Keyword inputs + controls ("use client", nuqs) |
| `frontend/app/explore/_components/SearchResults.tsx` | Query orchestrator ("use client", TanStack Query) |
| `frontend/app/explore/_components/TrendChart.tsx` | Recharts line chart ("use client") |
| `frontend/components/ui/*.tsx` | shadcn/ui components (Card, Badge, Skeleton, Tabs, Input, Button, Slider) |
| `frontend/components/charts/Sparkline.tsx` | SVG sparkline ("use client") |
| `frontend/components/charts/TrendLineChart.tsx` | Recharts line chart ("use client", dynamic import ssr:false) |
| `frontend/components/layout/Nav.tsx` | Navigation links |
| `frontend/components/layout/Header.tsx` | Site header + nav |
| `frontend/lib/api.ts` | FastAPI fetch wrapper + ApiError class |
| `frontend/lib/types.ts` | Shared TypeScript types (ApiResponse, TrendingKeyword, etc.) |
| `frontend/lib/query-keys.ts` | TanStack Query key factories |

---

## Task 1: Backend project setup

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/hn_dashboard/__init__.py`
- Create: `backend/hn_dashboard/config.py`

- [ ] **Step 1: Create `backend/pyproject.toml`**

```toml
[project]
name = "hn-dashboard-backend"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.34",
    "duckdb>=1.0",
    "pydantic-settings>=2.0",
    "structlog>=24.0",
    "click>=8.0",
    "slowapi>=0.1",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24",
    "httpx>=0.27",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

- [ ] **Step 2: Create `backend/hn_dashboard/__init__.py`**

Empty file.

- [ ] **Step 3: Create `backend/hn_dashboard/config.py`**

```python
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    sqlite_path: Path = Path("data/cache.db")
    duckdb_extension_dir: Path = Path(".duckdb_extensions")
    cors_origins: list[str] = ["http://localhost:3000"]
    duckdb_query_timeout_ms: int = 30000
    duckdb_http_timeout_ms: int = 30000
    batch_duckdb_http_timeout_ms: int = 120000
    hn_parquet_path: str = "hf://datasets/open-index/hacker-news/data/*/*.parquet"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    model_config = {"env_prefix": "", "env_file": ".env"}


settings = Settings()
```

- [ ] **Step 4: Install dependencies and verify**

Run: `cd backend && pip install -e ".[dev]"`
Expected: Successful installation.

- [ ] **Step 5: Verify config loads**

Run: `cd backend && python -c "from hn_dashboard.config import settings; print(settings.sqlite_path)"`
Expected: `data/cache.db`

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/hn_dashboard/__init__.py backend/hn_dashboard/config.py
git commit -m "feat(backend): initialize project with config"
```

---

## Task 2: Core utilities — keyword_utils

**Files:**
- Create: `backend/hn_dashboard/core/__init__.py`
- Create: `backend/hn_dashboard/core/keyword_utils.py`
- Create: `backend/tests/__init__.py`
- Create: `backend/tests/test_keyword_utils.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_keyword_utils.py
from hn_dashboard.core.keyword_utils import escape_like, normalize_keyword, is_valid_keyword, STOPWORDS


class TestEscapeLike:
    def test_no_special_chars(self):
        assert escape_like("hello") == "hello"

    def test_escapes_percent(self):
        assert escape_like("100%") == "100\\%"

    def test_escapes_underscore(self):
        assert escape_like("my_var") == "my\\_var"

    def test_escapes_backslash_first(self):
        # backslash must be escaped before % and _
        assert escape_like("a\\b%c_d") == "a\\\\b\\%c\\_d"

    def test_empty_string(self):
        assert escape_like("") == ""


class TestNormalizeKeyword:
    def test_lowercases(self):
        assert normalize_keyword("AI") == "ai"

    def test_strips_whitespace(self):
        assert normalize_keyword("  React  ") == "react"

    def test_preserves_internal_spaces(self):
        assert normalize_keyword("Machine Learning") == "machine learning"


class TestIsValidKeyword:
    def test_valid(self):
        assert is_valid_keyword("AI") is True

    def test_empty(self):
        assert is_valid_keyword("") is False

    def test_whitespace_only(self):
        assert is_valid_keyword("   ") is False

    def test_too_long(self):
        assert is_valid_keyword("x" * 101) is False

    def test_control_chars(self):
        assert is_valid_keyword("hello\x00world") is False

    def test_max_length_ok(self):
        assert is_valid_keyword("x" * 100) is True


class TestStopwords:
    def test_common_words_in_stopwords(self):
        for word in ["the", "a", "is", "show", "hn"]:
            assert word in STOPWORDS

    def test_tech_terms_not_in_stopwords(self):
        for word in ["python", "rust", "ai"]:
            assert word not in STOPWORDS
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_keyword_utils.py -v`
Expected: FAIL — module not found.

- [ ] **Step 3: Create `backend/hn_dashboard/core/__init__.py`**

Empty file.

- [ ] **Step 4: Implement `backend/hn_dashboard/core/keyword_utils.py`**

```python
import re

STOPWORDS = frozenset({
    # English common
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to",
    "for", "of", "and", "or", "not", "with", "by", "from", "it", "its",
    "this", "that", "as", "be", "has", "have", "had", "do", "does", "did",
    "will", "would", "can", "could", "should", "may", "might", "my", "your",
    "i", "we", "you", "he", "she", "they", "what", "how", "why", "who",
    "when", "where", "which", "no", "yes",
    # HN-specific
    "show", "ask", "tell", "hn", "new", "one", "use", "using", "get",
    "make", "just", "like", "more", "than", "about", "into", "over", "out",
    "up", "don't", "all", "any", "some", "other", "been", "being", "if",
    "but", "then",
})

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f]")


def escape_like(keyword: str) -> str:
    """Escape LIKE wildcard characters. Order: \\ first, then % and _."""
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalize_keyword(keyword: str) -> str:
    """Normalize keyword for cache storage: strip + lowercase."""
    return keyword.strip().lower()


def is_valid_keyword(keyword: str) -> bool:
    """Validate keyword input."""
    stripped = keyword.strip()
    if not stripped:
        return False
    if len(stripped) > 100:
        return False
    if _CONTROL_CHAR_RE.search(stripped):
        return False
    return True
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_keyword_utils.py -v`
Expected: All PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/hn_dashboard/core/ backend/tests/
git commit -m "feat(backend): add keyword_utils with escape_like, validation, stopwords"
```

---

## Task 3: SQLite cache store

**Files:**
- Create: `backend/hn_dashboard/core/cache_store.py`
- Create: `backend/tests/test_cache_store.py`
- Create: `backend/tests/conftest.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/conftest.py
import sqlite3
import pytest
from hn_dashboard.core.cache_store import CacheStore


@pytest.fixture
def cache_store(tmp_path):
    db_path = tmp_path / "test_cache.db"
    store = CacheStore(db_path)
    store.init_db()
    return store
```

```python
# backend/tests/test_cache_store.py
import json
import time


class TestCacheStoreInit:
    def test_creates_tables(self, cache_store):
        conn = cache_store._conn
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        table_names = [t[0] for t in tables]
        assert "metadata" in table_names
        assert "search_cache" in table_names
        assert "stats" in table_names
        assert "trending" in table_names

    def test_wal_mode(self, cache_store):
        result = cache_store._conn.execute("PRAGMA journal_mode").fetchone()
        assert result[0] == "wal"


class TestSearchCache:
    def test_get_miss(self, cache_store):
        result = cache_store.get_search_cache("ai", "yearly", 2020, 2025)
        assert result is None

    def test_set_and_get(self, cache_store):
        data = [{"period": "2020", "post_count": 100, "avg_score": 5.0}]
        cache_store.set_search_cache("ai", "yearly", 2020, 2025, data)
        result = cache_store.get_search_cache("ai", "yearly", 2020, 2025)
        assert result == data

    def test_case_insensitive_key(self, cache_store):
        data = [{"period": "2020", "post_count": 100, "avg_score": 5.0}]
        cache_store.set_search_cache("AI", "yearly", 2020, 2025, data)
        result = cache_store.get_search_cache("ai", "yearly", 2020, 2025)
        assert result == data

    def test_expired_cache_returns_none(self, cache_store):
        data = [{"period": "2020", "post_count": 100, "avg_score": 5.0}]
        cache_store.set_search_cache("ai", "yearly", 2020, 2025, data, ttl_seconds=0)
        time.sleep(0.1)
        result = cache_store.get_search_cache("ai", "yearly", 2020, 2025)
        assert result is None


class TestStaleFallback:
    def test_stale_returns_expired_data(self, cache_store):
        data = [{"period": "2020", "post_count": 100}]
        cache_store.set_search_cache("ai", "yearly", 2020, 2025, data, ttl_seconds=0)
        time.sleep(0.1)
        # Normal get returns None (expired)
        assert cache_store.get_search_cache("ai", "yearly", 2020, 2025) is None
        # Stale get returns data anyway (for upstream failure fallback)
        result = cache_store.get_search_cache_stale("ai", "yearly", 2020, 2025)
        assert result == data

    def test_stale_miss_returns_none(self, cache_store):
        result = cache_store.get_search_cache_stale("nonexistent", "yearly", 2020, 2025)
        assert result is None


class TestTrending:
    def test_get_empty(self, cache_store):
        result = cache_store.get_trending("7d")
        assert result == []

    def test_set_and_get(self, cache_store):
        keywords = [
            {
                "keyword": "AI",
                "post_count": 100,
                "change_pct": 25.0,
                "direction": "up",
                "sparkline": [10, 20, 30],
            }
        ]
        cache_store.set_trending("7d", keywords)
        result = cache_store.get_trending("7d")
        assert len(result) == 1
        assert result[0]["keyword"] == "AI"
        assert result[0]["sparkline"] == [10, 20, 30]


class TestStats:
    def test_get_empty(self, cache_store):
        result = cache_store.get_stats()
        assert result == {}

    def test_set_and_get(self, cache_store):
        stats = {"total_posts": "47000000", "top_keyword": "AI"}
        cache_store.set_stats(stats)
        result = cache_store.get_stats()
        assert result["total_posts"] == "47000000"


class TestMetadata:
    def test_get_missing_key(self, cache_store):
        assert cache_store.get_metadata("last_batch_at") is None

    def test_set_and_get(self, cache_store):
        cache_store.set_metadata("last_batch_at", "2026-03-19T00:00:00Z")
        assert cache_store.get_metadata("last_batch_at") == "2026-03-19T00:00:00Z"


class TestCleanup:
    def test_cleanup_expired(self, cache_store):
        data = [{"period": "2020", "post_count": 100}]
        cache_store.set_search_cache("old", "yearly", 2020, 2025, data, ttl_seconds=0)
        cache_store.set_search_cache("new", "yearly", 2020, 2025, data, ttl_seconds=3600)
        time.sleep(0.1)
        cache_store.cleanup_expired()
        assert cache_store.get_search_cache("old", "yearly", 2020, 2025) is None
        assert cache_store.get_search_cache("new", "yearly", 2020, 2025) is not None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_cache_store.py -v`
Expected: FAIL — CacheStore not found.

- [ ] **Step 3: Implement `backend/hn_dashboard/core/cache_store.py`**

```python
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .keyword_utils import normalize_keyword

_SCHEMA = """
CREATE TABLE IF NOT EXISTS search_cache (
    keyword TEXT NOT NULL COLLATE NOCASE,
    granularity TEXT NOT NULL,
    start_year INTEGER NOT NULL,
    end_year INTEGER NOT NULL,
    data JSON NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    PRIMARY KEY (keyword, granularity, start_year, end_year)
);

CREATE INDEX IF NOT EXISTS idx_search_cache_expires ON search_cache(expires_at);

CREATE TABLE IF NOT EXISTS trending (
    period TEXT NOT NULL,
    keyword TEXT NOT NULL,
    post_count INTEGER NOT NULL,
    change_pct REAL,
    direction TEXT NOT NULL,
    sparkline JSON NOT NULL,
    built_at TIMESTAMP NOT NULL,
    PRIMARY KEY (period, keyword)
);

CREATE TABLE IF NOT EXISTS stats (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    built_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_DEFAULT_TTL_SECONDS = 7 * 24 * 3600  # 7 days


class CacheStore:
    def __init__(self, db_path: Path):
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    def init_db(self):
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(_SCHEMA)

    def close(self):
        if self._conn:
            self._conn.close()

    # --- search_cache ---

    def get_search_cache(
        self, keyword: str, granularity: str, start_year: int, end_year: int
    ) -> list[dict] | None:
        normalized = normalize_keyword(keyword)
        row = self._conn.execute(
            "SELECT data FROM search_cache WHERE keyword = ? AND granularity = ? "
            "AND start_year = ? AND end_year = ? AND expires_at > CURRENT_TIMESTAMP",
            (normalized, granularity, start_year, end_year),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    def set_search_cache(
        self,
        keyword: str,
        granularity: str,
        start_year: int,
        end_year: int,
        data: list[dict],
        ttl_seconds: int = _DEFAULT_TTL_SECONDS,
    ):
        normalized = normalize_keyword(keyword)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO search_cache "
                "(keyword, granularity, start_year, end_year, data, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (normalized, granularity, start_year, end_year, json.dumps(data), expires_at.isoformat()),
            )
            self._conn.commit()

    # --- trending ---

    def get_trending(self, period: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT keyword, post_count, change_pct, direction, sparkline "
            "FROM trending WHERE period = ? ORDER BY "
            "CASE WHEN change_pct IS NULL THEN 1 ELSE 0 END, change_pct DESC",
            (period,),
        ).fetchall()
        return [
            {
                "keyword": r[0],
                "post_count": r[1],
                "change_pct": r[2],
                "direction": r[3],
                "sparkline": json.loads(r[4]),
            }
            for r in rows
        ]

    def set_trending(self, period: str, keywords: list[dict]):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute("DELETE FROM trending WHERE period = ?", (period,))
            for kw in keywords:
                self._conn.execute(
                    "INSERT INTO trending (period, keyword, post_count, change_pct, direction, sparkline, built_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (period, kw["keyword"], kw["post_count"], kw.get("change_pct"),
                     kw["direction"], json.dumps(kw["sparkline"]), now),
                )
            self._conn.commit()

    # --- stats ---

    def get_stats(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT key, value FROM stats").fetchall()
        return {r[0]: r[1] for r in rows}

    def set_stats(self, stats: dict[str, str]):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for key, value in stats.items():
                self._conn.execute(
                    "INSERT OR REPLACE INTO stats (key, value, built_at) VALUES (?, ?, ?)",
                    (key, str(value), now),
                )
            self._conn.commit()

    # --- metadata ---

    def get_metadata(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_metadata(self, key: str, value: str):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)", (key, value)
            )
            self._conn.commit()

    # --- stale fallback (ignores TTL for upstream failure recovery) ---

    def get_search_cache_stale(
        self, keyword: str, granularity: str, start_year: int, end_year: int
    ) -> list[dict] | None:
        """Get cached data ignoring TTL. Used when upstream is unavailable."""
        normalized = normalize_keyword(keyword)
        row = self._conn.execute(
            "SELECT data FROM search_cache WHERE keyword = ? AND granularity = ? "
            "AND start_year = ? AND end_year = ?",
            (normalized, granularity, start_year, end_year),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    # --- cleanup ---

    def cleanup_expired(self):
        with self._lock:
            self._conn.execute("DELETE FROM search_cache WHERE expires_at < CURRENT_TIMESTAMP")
            self._conn.commit()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_cache_store.py -v`
Expected: All PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/hn_dashboard/core/cache_store.py backend/tests/conftest.py backend/tests/test_cache_store.py
git commit -m "feat(backend): add SQLite cache store with WAL, TTL, and keyword normalization"
```

---

## Task 4: Pydantic response models

**Files:**
- Create: `backend/hn_dashboard/models/__init__.py`
- Create: `backend/hn_dashboard/models/responses.py`

- [ ] **Step 1: Create `backend/hn_dashboard/models/__init__.py`**

Empty file.

- [ ] **Step 2: Create `backend/hn_dashboard/models/responses.py`**

```python
from pydantic import BaseModel


class ApiMeta(BaseModel):
    generated_at: str
    data_updated_at: str | None = None
    cache_hit: bool = False
    stale_fallback: bool = False
    query_duration_ms: int = 0
    warning: str | None = None


class ApiErrorDetail(BaseModel):
    code: str
    message: str
    param: str | None = None
    details: dict | None = None


class ApiErrorResponse(BaseModel):
    error: ApiErrorDetail


class TrendingKeyword(BaseModel):
    keyword: str
    post_count: int
    change_pct: float | None = None
    direction: str  # "up", "down", "stable", "new"
    sparkline: list[int]


class TrendingQuery(BaseModel):
    period: str


class TrendingData(BaseModel):
    keywords: list[TrendingKeyword]
    query: TrendingQuery


class TrendingResponse(BaseModel):
    data: TrendingData
    meta: ApiMeta


class StatsData(BaseModel):
    total_posts: int | None = None
    trending_up_count: int | None = None
    top_keyword: str | None = None
    data_since: int | None = None


class StatsResponse(BaseModel):
    data: StatsData
    meta: ApiMeta


class SearchSeries(BaseModel):
    period: str
    post_count: int
    avg_score: float


class SearchResult(BaseModel):
    keyword: str
    series: list[SearchSeries]


class SearchQuery(BaseModel):
    keywords: list[str]
    start_year: int
    end_year: int
    granularity: str


class SearchData(BaseModel):
    results: list[SearchResult]
    query: SearchQuery


class SearchResponse(BaseModel):
    data: SearchData
    meta: ApiMeta


class HealthResponse(BaseModel):
    status: str
    duckdb_extension_loaded: bool
    sqlite: str
    last_batch_at: str | None = None


class HealthDeepResponse(BaseModel):
    status: str
    duckdb_remote_query: str
    query_duration_ms: int | None = None
    error: str | None = None
```

- [ ] **Step 3: Verify models import**

Run: `cd backend && python -c "from hn_dashboard.models.responses import TrendingResponse; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add backend/hn_dashboard/models/
git commit -m "feat(backend): add Pydantic response models"
```

---

## Task 5: DuckDB client

**Files:**
- Create: `backend/hn_dashboard/core/duckdb_client.py`
- Create: `backend/tests/test_duckdb_client.py`
- Create: `backend/tests/fixtures/` (test Parquet data)

- [ ] **Step 1: Create test Parquet fixture**

```python
# Run once to generate test data:
# cd backend && python -c "
import pandas as pd
from pathlib import Path
from datetime import datetime

Path('tests/fixtures').mkdir(parents=True, exist_ok=True)

data = {
    'id': list(range(1, 11)),
    'title': [
        'Show HN: My AI Project', 'React vs Vue comparison',
        'Learning Rust in 2024', 'AI and Machine Learning trends',
        'New Python release', 'Building with React',
        'AI startup funding', 'Rust performance benchmarks',
        'Python AI libraries', 'React hooks tutorial',
    ],
    'type': [1]*10,
    'score': [50, 30, 45, 60, 35, 25, 70, 55, 40, 20],
    'time': pd.to_datetime([
        '2023-01-15', '2023-02-20', '2023-03-10', '2023-06-05',
        '2024-01-10', '2024-03-15', '2024-06-20', '2024-09-01',
        '2025-01-05', '2025-03-10',
    ]),
}
df = pd.DataFrame(data)
df.to_parquet('tests/fixtures/test_hn_data.parquet', index=False)
print('Created test fixture')
# "
```

- [ ] **Step 2: Write failing tests**

```python
# backend/tests/test_duckdb_client.py
from pathlib import Path
import pytest
from hn_dashboard.core.duckdb_client import DuckDBClient

FIXTURE_PATH = str(Path(__file__).parent / "fixtures" / "test_hn_data.parquet")


class TestSearchKeyword:
    def test_yearly_results(self):
        client = DuckDBClient()
        results = client.search_keyword(FIXTURE_PATH, "ai", "yearly", 2023, 2025)
        assert len(results) > 0
        assert "period" in results[0]
        assert "post_count" in results[0]
        assert "avg_score" in results[0]

    def test_monthly_results(self):
        client = DuckDBClient()
        results = client.search_keyword(FIXTURE_PATH, "ai", "monthly", 2023, 2025)
        assert len(results) > 0
        # monthly format: YYYY-MM
        assert "-" in results[0]["period"]

    def test_no_results(self):
        client = DuckDBClient()
        results = client.search_keyword(FIXTURE_PATH, "zzzznotfound", "yearly", 2023, 2025)
        assert results == []

    def test_case_insensitive(self):
        client = DuckDBClient()
        upper = client.search_keyword(FIXTURE_PATH, "AI", "yearly", 2023, 2025)
        lower = client.search_keyword(FIXTURE_PATH, "ai", "yearly", 2023, 2025)
        assert upper == lower

    def test_escapes_like_chars(self):
        client = DuckDBClient()
        # should not crash
        results = client.search_keyword(FIXTURE_PATH, "100%", "yearly", 2023, 2025)
        assert isinstance(results, list)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_duckdb_client.py -v`
Expected: FAIL — DuckDBClient not found.

- [ ] **Step 4: Implement `backend/hn_dashboard/core/duckdb_client.py`**

```python
import duckdb

from .keyword_utils import escape_like, normalize_keyword

_QUERY_YEARLY = """
SELECT
    YEAR(time) AS period,
    COUNT(*) AS post_count,
    ROUND(AVG(score), 1) AS avg_score
FROM read_parquet($1)
WHERE type = 1
    AND LOWER(title) LIKE $2
    AND YEAR(time) BETWEEN $3 AND $4
GROUP BY period
ORDER BY period
"""

_QUERY_MONTHLY = """
SELECT
    STRFTIME('%Y-%m', time) AS period,
    COUNT(*) AS post_count,
    ROUND(AVG(score), 1) AS avg_score
FROM read_parquet($1)
WHERE type = 1
    AND LOWER(title) LIKE $2
    AND YEAR(time) BETWEEN $3 AND $4
GROUP BY period
ORDER BY period
"""


class DuckDBClient:
    def __init__(self, extension_dir: str | None = None,
                 http_timeout_ms: int = 30000, query_timeout_ms: int = 30000):
        self._extension_dir = extension_dir
        self._http_timeout_ms = http_timeout_ms
        self._query_timeout_ms = query_timeout_ms

    def _create_connection(self) -> duckdb.DuckDBPyConnection:
        config = {}
        if self._extension_dir:
            config["extension_directory"] = self._extension_dir
        conn = duckdb.connect(config=config)
        conn.execute(f"SET http_timeout={self._http_timeout_ms}")
        conn.execute(f"SET query_timeout={self._query_timeout_ms}")
        return conn

    def search_keyword(
        self, parquet_path: str, keyword: str, granularity: str,
        start_year: int, end_year: int,
    ) -> list[dict]:
        normalized = normalize_keyword(keyword)
        escaped = escape_like(normalized)
        like_pattern = f"%{escaped}%"
        query = _QUERY_MONTHLY if granularity == "monthly" else _QUERY_YEARLY

        conn = self._create_connection()
        try:
            result = conn.execute(query, [parquet_path, like_pattern, start_year, end_year])
            rows = result.fetchall()
            columns = [desc[0] for desc in result.description]
            return [dict(zip(columns, row)) for row in rows]
        finally:
            conn.close()

    def health_check_deep(self, parquet_path: str) -> tuple[bool, int]:
        """Run a minimal query to verify remote Parquet access. Returns (success, duration_ms)."""
        import time
        conn = self._create_connection()
        conn.execute("SET query_timeout=5000")
        start = time.monotonic()
        try:
            conn.execute(f"SELECT 1 FROM read_parquet('{parquet_path}') LIMIT 1")
            duration = int((time.monotonic() - start) * 1000)
            return True, duration
        except Exception:
            duration = int((time.monotonic() - start) * 1000)
            return False, duration
        finally:
            conn.close()
```

- [ ] **Step 5: Generate test fixture and run tests**

Run: `cd backend && python -c "<fixture generation script from step 1>" && python -m pytest tests/test_duckdb_client.py -v`
Expected: All PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/hn_dashboard/core/duckdb_client.py backend/tests/test_duckdb_client.py backend/tests/fixtures/
git commit -m "feat(backend): add DuckDB client with search and health check"
```

---

## Task 6: FastAPI app setup (lifespan, CORS, error handling)

**Files:**
- Create: `backend/hn_dashboard/lifespan.py`
- Create: `backend/hn_dashboard/dependencies.py`
- Create: `backend/app.py`

- [ ] **Step 1: Create `backend/hn_dashboard/lifespan.py`**

```python
import contextlib
from pathlib import Path

import duckdb
import structlog

from .config import settings
from .core.cache_store import CacheStore

logger = structlog.get_logger()


@contextlib.asynccontextmanager
async def lifespan(app):
    # Preinstall httpfs extension
    ext_dir = settings.duckdb_extension_dir
    ext_dir.mkdir(parents=True, exist_ok=True)
    try:
        conn = duckdb.connect(config={"extension_directory": str(ext_dir)})
        conn.execute("INSTALL httpfs; LOAD httpfs;")
        conn.close()
        app.state.duckdb_extension_loaded = True
        logger.info("httpfs extension installed", extension_dir=str(ext_dir))
    except Exception as e:
        app.state.duckdb_extension_loaded = False
        logger.error("httpfs extension install failed", error=str(e))

    # Init SQLite
    store = CacheStore(settings.sqlite_path)
    store.init_db()
    app.state.cache_store = store
    logger.info("SQLite cache initialized", path=str(settings.sqlite_path))

    yield

    store.close()
```

- [ ] **Step 2: Create `backend/hn_dashboard/dependencies.py`**

```python
from fastapi import Request

from .config import settings
from .core.cache_store import CacheStore
from .core.duckdb_client import DuckDBClient


def get_cache_store(request: Request) -> CacheStore:
    return request.app.state.cache_store


def get_duckdb_client() -> DuckDBClient:
    return DuckDBClient(
        extension_dir=str(settings.duckdb_extension_dir),
        http_timeout_ms=settings.duckdb_http_timeout_ms,
        query_timeout_ms=settings.duckdb_query_timeout_ms,
    )
```

- [ ] **Step 3: Create `backend/hn_dashboard/exceptions.py`**

Separate module to avoid circular imports (routes import this, not `app.py`):

```python
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import duckdb

from hn_dashboard.models.responses import ApiErrorResponse, ApiErrorDetail


class ApiException(Exception):
    def __init__(self, status_code: int, code: str, message: str,
                 param: str | None = None, details: dict | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.param = param
        self.details = details


async def api_exception_handler(request: Request, exc: ApiException):
    return JSONResponse(
        status_code=exc.status_code,
        content=ApiErrorResponse(
            error=ApiErrorDetail(
                code=exc.code, message=exc.message,
                param=exc.param, details=exc.details,
            )
        ).model_dump(),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first = errors[0] if errors else {}
    return JSONResponse(
        status_code=400,
        content=ApiErrorResponse(
            error=ApiErrorDetail(
                code="VALIDATION_ERROR",
                message=first.get("msg", "Validation error"),
                param=str(first.get("loc", ["unknown"])[-1]),
            )
        ).model_dump(),
    )


async def duckdb_exception_handler(request: Request, exc: duckdb.Error):
    error_msg = str(exc)
    if "timeout" in error_msg.lower() or "query_timeout" in error_msg.lower():
        return JSONResponse(
            status_code=504,
            content=ApiErrorResponse(
                error=ApiErrorDetail(code="QUERY_TIMEOUT", message="Query exceeded time limit")
            ).model_dump(),
        )
    if "http" in error_msg.lower() or "connection" in error_msg.lower():
        return JSONResponse(
            status_code=503,
            content=ApiErrorResponse(
                error=ApiErrorDetail(code="UPSTREAM_UNAVAILABLE", message="Data source is unreachable")
            ).model_dump(),
        )
    return JSONResponse(
        status_code=500,
        content=ApiErrorResponse(
            error=ApiErrorDetail(code="INTERNAL_ERROR", message="An unexpected error occurred")
        ).model_dump(),
    )


async def general_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content=ApiErrorResponse(
            error=ApiErrorDetail(code="INTERNAL_ERROR", message="An unexpected error occurred")
        ).model_dump(),
    )
```

- [ ] **Step 4: Create `backend/app.py`**

```python
import duckdb
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from hn_dashboard.config import settings
from hn_dashboard.lifespan import lifespan
from hn_dashboard.exceptions import (
    ApiException, api_exception_handler, validation_exception_handler,
    duckdb_exception_handler, general_exception_handler,
)

app = FastAPI(title="HN Trend Dashboard API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type", "Accept"],
)

app.add_exception_handler(ApiException, api_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(duckdb.Error, duckdb_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)
```

- [ ] **Step 5: Verify app starts**

Run: `cd backend && python -c "from app import app; print(app.title)"`
Expected: `HN Trend Dashboard API`

- [ ] **Step 6: Commit**

```bash
git add backend/hn_dashboard/lifespan.py backend/hn_dashboard/dependencies.py backend/hn_dashboard/exceptions.py backend/app.py
git commit -m "feat(backend): add FastAPI app with lifespan, CORS, and error handling"
```

---

## Task 7: Health API routes

**Files:**
- Create: `backend/hn_dashboard/api/__init__.py`
- Create: `backend/hn_dashboard/api/routes/__init__.py`
- Create: `backend/hn_dashboard/api/routes/health.py`
- Create: `backend/tests/test_api_health.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_api_health.py
from fastapi.testclient import TestClient
from app import app


client = TestClient(app)


class TestHealth:
    def test_returns_200(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "duckdb_extension_loaded" in body
        assert "sqlite" in body

    def test_no_cache_header(self):
        resp = client.get("/api/health")
        assert resp.headers.get("cache-control") == "no-cache"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_api_health.py -v`
Expected: FAIL — route not found.

- [ ] **Step 3: Create package files and implement route**

Create `backend/hn_dashboard/api/__init__.py` and `backend/hn_dashboard/api/routes/__init__.py` (empty files).

```python
# backend/hn_dashboard/api/routes/health.py
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from hn_dashboard.dependencies import get_cache_store, get_duckdb_client
from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient

router = APIRouter(prefix="/api")


@router.get("/health")
async def health(request: Request, store: CacheStore = Depends(get_cache_store)):
    duckdb_ok = getattr(request.app.state, "duckdb_extension_loaded", False)
    try:
        store.get_metadata("last_batch_at")
        sqlite_status = "available"
    except Exception:
        sqlite_status = "unavailable"

    last_batch = store.get_metadata("last_batch_at")
    status = "ok" if duckdb_ok and sqlite_status == "available" else "degraded"
    status_code = 200 if status == "ok" else 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": status,
            "duckdb_extension_loaded": duckdb_ok,
            "sqlite": sqlite_status,
            "last_batch_at": last_batch,
        },
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/health/deep")
async def health_deep(
    client: DuckDBClient = Depends(get_duckdb_client),
):
    success, duration_ms = client.health_check_deep(settings.hn_parquet_path)
    status = "ok" if success else "degraded"
    status_code = 200 if success else 503

    content = {
        "status": status,
        "duckdb_remote_query": "available" if success else "unavailable",
        "query_duration_ms": duration_ms,
    }
    if not success:
        content["error"] = f"Remote query failed after {duration_ms}ms"

    return JSONResponse(status_code=status_code, content=content, headers={"Cache-Control": "no-cache"})
```

- [ ] **Step 4: Register router in `app.py`**

Add to `backend/app.py`:

```python
from hn_dashboard.api.routes.health import router as health_router
app.include_router(health_router)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_api_health.py -v`
Expected: All PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/hn_dashboard/api/ backend/tests/test_api_health.py backend/app.py
git commit -m "feat(backend): add health and health/deep endpoints"
```

---

## Task 8: Stats and Trending API routes

**Files:**
- Create: `backend/hn_dashboard/api/routes/stats.py`
- Create: `backend/hn_dashboard/api/routes/trending.py`
- Create: `backend/tests/test_api_stats.py`
- Create: `backend/tests/test_api_trending.py`

- [ ] **Step 1: Write failing tests for stats**

```python
# backend/tests/test_api_stats.py
from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


class TestStats:
    def test_returns_200_with_envelope(self):
        resp = client.get("/api/stats")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert "meta" in body
        assert "generated_at" in body["meta"]

    def test_empty_when_no_batch(self):
        resp = client.get("/api/stats")
        body = resp.json()
        assert body["data"]["total_posts"] is None

    def test_cache_control_header(self):
        resp = client.get("/api/stats")
        cc = resp.headers.get("cache-control", "")
        assert "max-age=3600" in cc
```

- [ ] **Step 2: Write failing tests for trending**

```python
# backend/tests/test_api_trending.py
from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


class TestTrending:
    def test_returns_200(self):
        resp = client.get("/api/trending")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert "keywords" in body["data"]
        assert "query" in body["data"]

    def test_default_period_is_7d(self):
        resp = client.get("/api/trending")
        body = resp.json()
        assert body["data"]["query"]["period"] == "7d"

    def test_custom_period(self):
        resp = client.get("/api/trending?period=30d")
        body = resp.json()
        assert body["data"]["query"]["period"] == "30d"

    def test_invalid_period(self):
        resp = client.get("/api/trending?period=2d")
        assert resp.status_code == 400

    def test_empty_keywords_when_no_batch(self):
        resp = client.get("/api/trending")
        body = resp.json()
        assert body["data"]["keywords"] == []
        assert body["meta"]["data_updated_at"] is None

    def test_cache_control_header(self):
        resp = client.get("/api/trending")
        cc = resp.headers.get("cache-control", "")
        assert "max-age=3600" in cc
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_api_stats.py tests/test_api_trending.py -v`
Expected: FAIL.

- [ ] **Step 4: Implement stats route**

```python
# backend/hn_dashboard/api/routes/stats.py
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.dependencies import get_cache_store

router = APIRouter(prefix="/api")

_CACHE_CONTROL = "public, max-age=3600, stale-while-revalidate=86400"


@router.get("/stats")
async def get_stats(store: CacheStore = Depends(get_cache_store)):
    stats = store.get_stats()
    last_batch = store.get_metadata("last_batch_at")

    data = {
        "total_posts": int(stats["total_posts"]) if "total_posts" in stats else None,
        "trending_up_count": int(stats["trending_up_count"]) if "trending_up_count" in stats else None,
        "top_keyword": stats.get("top_keyword"),
        "data_since": int(stats["data_since"]) if "data_since" in stats else None,
    }

    return JSONResponse(
        content={
            "data": data,
            "meta": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "data_updated_at": last_batch,
                "cache_hit": True,
                "stale_fallback": False,
                "query_duration_ms": 0,
            },
        },
        headers={"Cache-Control": _CACHE_CONTROL},
    )
```

- [ ] **Step 5: Implement trending route**

```python
# backend/hn_dashboard/api/routes/trending.py
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from hn_dashboard.exceptions import ApiException
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.dependencies import get_cache_store

router = APIRouter(prefix="/api")

_VALID_PERIODS = {"7d", "30d", "90d", "1y"}
_CACHE_CONTROL = "public, max-age=3600, stale-while-revalidate=86400"


@router.get("/trending")
async def get_trending(
    period: str = Query(default="7d"),
    store: CacheStore = Depends(get_cache_store),
):
    if period not in _VALID_PERIODS:
        raise ApiException(
            status_code=400,
            code="INVALID_PERIOD",
            message=f"period must be one of: {', '.join(sorted(_VALID_PERIODS))}",
            param="period",
            details={"provided": period, "allowed": sorted(_VALID_PERIODS)},
        )

    keywords = store.get_trending(period)
    last_batch = store.get_metadata("last_batch_at")

    return JSONResponse(
        content={
            "data": {
                "keywords": keywords,
                "query": {"period": period},
            },
            "meta": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "data_updated_at": last_batch,
                "cache_hit": True,
                "stale_fallback": False,
                "query_duration_ms": 0,
            },
        },
        headers={"Cache-Control": _CACHE_CONTROL},
    )
```

- [ ] **Step 6: Register routers in `app.py`**

Add imports and `app.include_router(...)` for both routers.

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_api_stats.py tests/test_api_trending.py -v`
Expected: All PASS.

- [ ] **Step 8: Commit**

```bash
git add backend/hn_dashboard/api/routes/stats.py backend/hn_dashboard/api/routes/trending.py \
       backend/tests/test_api_stats.py backend/tests/test_api_trending.py backend/app.py
git commit -m "feat(backend): add /api/stats and /api/trending endpoints"
```

---

## Task 9: Search API route

**Files:**
- Create: `backend/hn_dashboard/api/routes/search.py`
- Create: `backend/tests/test_api_search.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_api_search.py
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from app import app

client = TestClient(app)


class TestSearchValidation:
    def test_missing_keywords(self):
        resp = client.get("/api/search")
        assert resp.status_code == 400

    def test_too_many_keywords(self):
        resp = client.get("/api/search?keywords=a,b,c,d,e,f")
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "TOO_MANY_KEYWORDS"

    def test_keyword_too_long(self):
        long_kw = "x" * 101
        resp = client.get(f"/api/search?keywords={long_kw}")
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "KEYWORD_TOO_LONG"

    def test_invalid_year_range(self):
        resp = client.get("/api/search?keywords=ai&start_year=2025&end_year=2020")
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "INVALID_YEAR_RANGE"

    def test_year_below_minimum(self):
        resp = client.get("/api/search?keywords=ai&start_year=2005")
        assert resp.status_code == 400


class TestSearchResponse:
    @patch("hn_dashboard.api.routes.search._search_single_keyword")
    def test_returns_envelope(self, mock_search):
        mock_search.return_value = (
            [{"period": "2020", "post_count": 100, "avg_score": 5.0}],
            False,  # cache_hit
        )
        resp = client.get("/api/search?keywords=ai")
        assert resp.status_code == 200
        body = resp.json()
        assert "data" in body
        assert "results" in body["data"]
        assert "query" in body["data"]
        assert "meta" in body

    @patch("hn_dashboard.api.routes.search._search_single_keyword")
    def test_multiple_keywords(self, mock_search):
        mock_search.return_value = (
            [{"period": "2020", "post_count": 50, "avg_score": 3.0}],
            False,
        )
        resp = client.get("/api/search?keywords=ai,react")
        body = resp.json()
        assert len(body["data"]["results"]) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_api_search.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement search route**

```python
# backend/hn_dashboard/api/routes/search.py
import asyncio
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from hn_dashboard.exceptions import ApiException
from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient
from hn_dashboard.core.keyword_utils import is_valid_keyword, normalize_keyword
from hn_dashboard.dependencies import get_cache_store, get_duckdb_client

router = APIRouter(prefix="/api")


def _search_single_keyword(
    keyword: str, granularity: str, start_year: int, end_year: int,
    store: CacheStore, client: DuckDBClient,
) -> tuple[list[dict], bool]:
    """Search for a single keyword. Returns (results, cache_hit)."""
    normalized = normalize_keyword(keyword)

    cached = store.get_search_cache(normalized, granularity, start_year, end_year)
    if cached is not None:
        return cached, True

    try:
        results = client.search_keyword(
            settings.hn_parquet_path, normalized, granularity, start_year, end_year,
        )
    except Exception:
        # Fallback to stale cache (ignores TTL) when upstream fails
        stale = store.get_search_cache_stale(normalized, granularity, start_year, end_year)
        if stale is not None:
            return stale, True  # stale_fallback handled at caller level
        raise

    store.set_search_cache(normalized, granularity, start_year, end_year, results)
    return results, False


@router.get("/search")
async def search(
    keywords: str = Query(default=None),
    start_year: int = Query(default=2010),
    end_year: int = Query(default=None),
    granularity: str = Query(default="yearly"),
    store: CacheStore = Depends(get_cache_store),
    client: DuckDBClient = Depends(get_duckdb_client),
):
    if end_year is None:
        end_year = datetime.now().year

    # Validation
    if not keywords:
        raise ApiException(400, "KEYWORD_EMPTY", "At least one keyword is required", "keywords")

    keyword_list = [kw.strip() for kw in keywords.split(",") if kw.strip()]
    if not keyword_list:
        raise ApiException(400, "KEYWORD_EMPTY", "At least one keyword is required", "keywords")

    if len(keyword_list) > 5:
        raise ApiException(
            400, "TOO_MANY_KEYWORDS", "Maximum 5 keywords allowed", "keywords",
            details={"provided": len(keyword_list), "max": 5},
        )

    for kw in keyword_list:
        if len(kw) > 100:
            raise ApiException(
                400, "KEYWORD_TOO_LONG", f"Keyword must be at most 100 characters", "keywords",
                details={"keyword": kw, "length": len(kw), "max": 100},
            )
        if not is_valid_keyword(kw):
            raise ApiException(
                400, "KEYWORD_INVALID_CHARS", "Keyword contains invalid characters", "keywords",
            )

    if start_year < 2006:
        raise ApiException(
            400, "INVALID_YEAR_RANGE", "start_year must be >= 2006", "start_year",
            details={"provided": start_year, "min": 2006},
        )

    if end_year < start_year:
        raise ApiException(
            400, "INVALID_YEAR_RANGE", "end_year must be >= start_year", "end_year",
            details={"start_year": start_year, "end_year": end_year},
        )

    if granularity not in ("yearly", "monthly"):
        raise ApiException(400, "INVALID_GRANULARITY", "granularity must be 'yearly' or 'monthly'", "granularity")

    # Execute searches
    start_time = time.monotonic()
    loop = asyncio.get_event_loop()

    async def search_one(kw):
        return await loop.run_in_executor(
            None, _search_single_keyword, kw, granularity, start_year, end_year, store, client,
        )

    results_raw = await asyncio.gather(*[search_one(kw) for kw in keyword_list], return_exceptions=True)

    duration_ms = int((time.monotonic() - start_time) * 1000)

    results = []
    any_cache_hit = False
    any_stale = False

    for kw, result in zip(keyword_list, results_raw):
        if isinstance(result, Exception):
            results.append({"keyword": kw, "series": []})
            any_stale = True
        else:
            series, cache_hit = result
            if cache_hit:
                any_cache_hit = True
            results.append({
                "keyword": kw,
                "series": [
                    {"period": str(r["period"]), "post_count": r["post_count"], "avg_score": float(r["avg_score"])}
                    for r in series
                ],
            })

    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_updated_at": datetime.now(timezone.utc).isoformat(),
        "cache_hit": any_cache_hit and not any_stale,
        "stale_fallback": any_stale,
        "query_duration_ms": duration_ms,
    }

    # Warn if too many data points
    total_points = sum(len(r["series"]) for r in results)
    if total_points > 120:
        meta["warning"] = "Large dataset: consider narrowing the date range"

    return JSONResponse(
        content={
            "data": {
                "results": results,
                "query": {
                    "keywords": keyword_list,
                    "start_year": start_year,
                    "end_year": end_year,
                    "granularity": granularity,
                },
            },
            "meta": meta,
        },
        headers={"Cache-Control": "private, max-age=600"},
    )
```

- [ ] **Step 4: Register router in `app.py`**

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_api_search.py -v`
Expected: All PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/hn_dashboard/api/routes/search.py backend/tests/test_api_search.py backend/app.py
git commit -m "feat(backend): add /api/search endpoint with validation and caching"
```

---

## Task 10: Batch CLI

**Files:**
- Create: `backend/hn_dashboard/batch/__init__.py`
- Create: `backend/hn_dashboard/batch/builder.py`
- Create: `backend/hn_dashboard/batch/cli.py`
- Create: `backend/tests/test_batch_builder.py`

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_batch_builder.py
from pathlib import Path
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.batch.builder import compute_trending_from_counts

FIXTURE_PATH = str(Path(__file__).parent / "fixtures" / "test_hn_data.parquet")


class TestComputeTrending:
    def test_computes_change_pct(self):
        current = {"ai": 100, "react": 50}
        previous = {"ai": 80, "react": 100}
        result = compute_trending_from_counts(current, previous, sparklines={"ai": [80, 90, 100], "react": [100, 75, 50]})
        ai = next(r for r in result if r["keyword"] == "ai")
        assert ai["change_pct"] == 25.0
        assert ai["direction"] == "up"

        react = next(r for r in result if r["keyword"] == "react")
        assert react["change_pct"] == -50.0
        assert react["direction"] == "down"

    def test_new_keyword(self):
        current = {"ai": 100}
        previous = {}
        result = compute_trending_from_counts(current, previous, sparklines={"ai": [100]})
        assert result[0]["direction"] == "new"
        assert result[0]["change_pct"] is None

    def test_stable_keyword(self):
        current = {"ai": 100}
        previous = {"ai": 95}
        result = compute_trending_from_counts(current, previous, sparklines={"ai": [95, 100]})
        assert result[0]["direction"] == "stable"

    def test_filters_low_count(self):
        current = {"ai": 100, "xyz": 3}
        previous = {"ai": 80, "xyz": 1}
        result = compute_trending_from_counts(current, previous, sparklines={"ai": [80, 100], "xyz": [1, 3]})
        keywords = [r["keyword"] for r in result]
        assert "xyz" not in keywords

    def test_limits_to_50(self):
        current = {f"kw{i}": 100 + i for i in range(60)}
        previous = {f"kw{i}": 50 for i in range(60)}
        sparklines = {f"kw{i}": [50, 100 + i] for i in range(60)}
        result = compute_trending_from_counts(current, previous, sparklines=sparklines)
        assert len(result) <= 50
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_batch_builder.py -v`
Expected: FAIL.

- [ ] **Step 3: Create `backend/hn_dashboard/batch/__init__.py`** (empty)

- [ ] **Step 4: Implement `backend/hn_dashboard/batch/builder.py`**

```python
from datetime import datetime, timezone


def compute_trending_from_counts(
    current: dict[str, int],
    previous: dict[str, int],
    sparklines: dict[str, list[int]],
    min_count: int = 5,
    max_results: int = 50,
) -> list[dict]:
    """Compute trending keywords from current/previous period counts."""
    results = []

    for keyword, count in current.items():
        if count < min_count:
            continue

        prev_count = previous.get(keyword, 0)
        if prev_count == 0:
            change_pct = None
            direction = "new"
        else:
            change_pct = round(((count - prev_count) / prev_count) * 100, 1)
            if change_pct > 10:
                direction = "up"
            elif change_pct < -10:
                direction = "down"
            else:
                direction = "stable"

        results.append({
            "keyword": keyword,
            "post_count": count,
            "change_pct": change_pct,
            "direction": direction,
            "sparkline": sparklines.get(keyword, []),
        })

    # Sort: non-null change_pct descending, then new keywords at end
    results.sort(key=lambda r: (r["change_pct"] is None, -(r["change_pct"] or 0)))
    return results[:max_results]
```

- [ ] **Step 5: Add keyword extraction and sparkline methods to `DuckDBClient`**

Add to `backend/hn_dashboard/core/duckdb_client.py`:

```python
def extract_top_keywords(self, parquet_path: str, since_sql: str, limit: int = 100) -> list[str]:
    """Extract top keywords from story titles since the given date expression."""
    from .keyword_utils import STOPWORDS
    conn = self._create_connection()
    try:
        rows = conn.execute(f"""
            SELECT UNNEST(string_split(LOWER(title), ' ')) AS word, COUNT(*) AS cnt
            FROM read_parquet('{parquet_path}')
            WHERE type = 1 AND time >= {since_sql}
            GROUP BY word
            HAVING cnt >= 5
            ORDER BY cnt DESC
            LIMIT 500
        """).fetchall()
        return [r[0] for r in rows if r[0] not in STOPWORDS and len(r[0]) > 1][:limit]
    finally:
        conn.close()

def count_keyword_by_period(
    self, parquet_path: str, keyword: str, period_sql: str, group_fmt: str,
) -> dict[str, int]:
    """Count posts containing keyword grouped by period.
    period_sql: WHERE clause for the time range.
    group_fmt: STRFTIME format for grouping (e.g. '%Y-%m-%d' for daily, '%Y-%m' for monthly).
    Returns dict of {period_str: count}.
    """
    from .keyword_utils import escape_like, normalize_keyword
    normalized = normalize_keyword(keyword)
    escaped = escape_like(normalized)
    like_pattern = f"%{escaped}%"
    conn = self._create_connection()
    try:
        rows = conn.execute(f"""
            SELECT STRFTIME('{group_fmt}', time) AS p, COUNT(*) AS cnt
            FROM read_parquet('{parquet_path}')
            WHERE type = 1 AND LOWER(title) LIKE ? AND {period_sql}
            GROUP BY p ORDER BY p
        """, [like_pattern]).fetchall()
        return {r[0]: r[1] for r in rows}
    finally:
        conn.close()
```

- [ ] **Step 6: Implement `backend/hn_dashboard/batch/cli.py`**

```python
import click
import structlog
from datetime import datetime, timezone

from hn_dashboard.config import settings
from hn_dashboard.core.cache_store import CacheStore
from hn_dashboard.core.duckdb_client import DuckDBClient
from .builder import compute_trending_from_counts

logger = structlog.get_logger()

# Period configs: (period_name, current_range_sql, previous_range_sql, group_fmt, sparkline_range_sql)
PERIOD_CONFIGS = {
    "90d": {
        "current": "time >= CURRENT_DATE - INTERVAL 90 DAY",
        "previous": "time >= CURRENT_DATE - INTERVAL 180 DAY AND time < CURRENT_DATE - INTERVAL 90 DAY",
        "group_fmt": "%Y-%m",
        "sparkline_range": "time >= CURRENT_DATE - INTERVAL 180 DAY",
    },
    "1y": {
        "current": "time >= CURRENT_DATE - INTERVAL 365 DAY",
        "previous": "time >= CURRENT_DATE - INTERVAL 730 DAY AND time < CURRENT_DATE - INTERVAL 365 DAY",
        "group_fmt": "%Y-%m",
        "sparkline_range": "time >= CURRENT_DATE - INTERVAL 365 DAY",
    },
}


@click.group()
def cli():
    """HN Trend Dashboard batch operations."""
    pass


@cli.command()
def build_cache():
    """Build trending keywords cache and stats."""
    logger.info("batch_start")
    store = CacheStore(settings.sqlite_path)
    store.init_db()

    client = DuckDBClient(
        extension_dir=str(settings.duckdb_extension_dir),
        http_timeout_ms=settings.batch_duckdb_http_timeout_ms,
        query_timeout_ms=settings.batch_duckdb_http_timeout_ms,
    )

    parquet = settings.hn_parquet_path

    # Step 1: Extract top keywords from recent data
    logger.info("extracting_keywords")
    keywords = client.extract_top_keywords(parquet, "CURRENT_DATE - INTERVAL 90 DAY")
    logger.info("keywords_extracted", count=len(keywords))

    # Step 2: Compute trending for each period
    for period_name, cfg in PERIOD_CONFIGS.items():
        logger.info("computing_period", period=period_name)
        current_counts = {}
        previous_counts = {}
        sparklines = {}

        for kw in keywords:
            try:
                cur = client.count_keyword_by_period(parquet, kw, cfg["current"], cfg["group_fmt"])
                prev = client.count_keyword_by_period(parquet, kw, cfg["previous"], cfg["group_fmt"])
                current_counts[kw] = sum(cur.values())
                previous_counts[kw] = sum(prev.values())
                # Sparkline: current period broken down by group
                spark = client.count_keyword_by_period(parquet, kw, cfg["sparkline_range"], cfg["group_fmt"])
                sparklines[kw] = [spark.get(p, 0) for p in sorted(spark.keys())]
            except Exception as e:
                logger.warning("keyword_query_failed", keyword=kw, error=str(e))

        trending = compute_trending_from_counts(current_counts, previous_counts, sparklines)

        # Atomic update: delete + insert in single transaction
        store.set_trending(period_name, trending)
        logger.info("period_complete", period=period_name, keywords=len(trending))

    # Step 3: Compute stats
    logger.info("computing_stats")
    trending_7d_or_90d = store.get_trending("90d")  # Use 90d as primary
    up_count = sum(1 for kw in trending_7d_or_90d if kw["direction"] == "up")
    top_kw = trending_7d_or_90d[0]["keyword"] if trending_7d_or_90d else ""

    store.set_stats({
        "total_posts": "0",  # TODO: count total from DuckDB if needed
        "trending_up_count": str(up_count),
        "top_keyword": top_kw,
        "data_since": "2006",
    })

    # Step 4: Update metadata and cleanup
    store.set_metadata("last_batch_at", datetime.now(timezone.utc).isoformat())
    store.cleanup_expired()
    store.close()

    logger.info("batch_complete")


if __name__ == "__main__":
    cli()
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_batch_builder.py -v`
Expected: All PASS.

- [ ] **Step 7: Verify CLI runs**

Run: `cd backend && python -m hn_dashboard.batch.cli build-cache`
Expected: Batch completes (with placeholder data).

- [ ] **Step 8: Commit**

```bash
git add backend/hn_dashboard/batch/ backend/tests/test_batch_builder.py
git commit -m "feat(backend): add batch CLI with trending computation"
```

---

## Task 11: Frontend project setup

**Files:**
- Create: `frontend/` (Next.js project)

- [ ] **Step 1: Create Next.js project**

Run: `cd /Users/koshun/projects/hn-dashboard && npx create-next-app@latest frontend --typescript --tailwind --eslint --app --src-dir=false --import-alias="@/*" --use-npm`

- [ ] **Step 2: Install dependencies**

Run: `cd frontend && npm install @tanstack/react-query nuqs recharts && npm install -D @types/node`

- [ ] **Step 3: Initialize shadcn/ui**

Run: `cd frontend && npx shadcn@latest init -d`

Then install needed components:
Run: `cd frontend && npx shadcn@latest add card badge skeleton tabs input button slider`

- [ ] **Step 4: Commit**

```bash
git add frontend/
git commit -m "feat(frontend): initialize Next.js project with shadcn/ui"
```

---

## Task 12: Frontend types, API client, and query keys

**Files:**
- Create: `frontend/lib/types.ts`
- Create: `frontend/lib/api.ts`
- Create: `frontend/lib/query-keys.ts`

- [ ] **Step 1: Create `frontend/lib/types.ts`**

Copy the TypeScript type definitions from the spec's "TypeScript 型定義" section (ApiMeta, ApiResponse, TrendingKeyword, StatsData, SearchResult, etc.).

- [ ] **Step 2: Create `frontend/lib/api.ts`**

```typescript
import type { ApiResponse, TrendingData, StatsData, SearchData, ApiErrorBody } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  code: string;
  param?: string;
  details?: Record<string, unknown>;

  constructor(body: ApiErrorBody) {
    super(body.message);
    this.code = body.code;
    this.param = body.param;
    this.details = body.details;
  }
}

async function fetchApi<T>(path: string): Promise<ApiResponse<T>> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    const body = await res.json();
    throw new ApiError(body.error);
  }
  return res.json();
}

export async function fetchTrending(period: string = "7d") {
  return fetchApi<TrendingData>(`/api/trending?period=${period}`);
}

export async function fetchStats() {
  return fetchApi<StatsData>("/api/stats");
}

export async function fetchSearch(params: {
  keywords: string[];
  startYear: number;
  endYear: number;
  granularity: string;
}) {
  const qs = new URLSearchParams({
    keywords: params.keywords.join(","),
    start_year: String(params.startYear),
    end_year: String(params.endYear),
    granularity: params.granularity,
  });
  return fetchApi<SearchData>(`/api/search?${qs}`);
}
```

- [ ] **Step 3: Create `frontend/lib/query-keys.ts`**

```typescript
export const queryKeys = {
  trending: (period: string) => ["trending", period] as const,
  stats: () => ["stats"] as const,
  search: (keyword: string, startYear: number, endYear: number, granularity: string) =>
    ["search", keyword, startYear, endYear, granularity] as const,
};
```

- [ ] **Step 4: Commit**

```bash
git add frontend/lib/
git commit -m "feat(frontend): add API client, types, and query keys"
```

---

## Task 13: Frontend layout, theme, and Header

**Files:**
- Modify: `frontend/app/layout.tsx`
- Modify: `frontend/app/globals.css`
- Modify: `frontend/tailwind.config.ts`
- Create: `frontend/components/layout/Header.tsx`

- [ ] **Step 1: Update `tailwind.config.ts` with dark theme colors**

Add the custom color palette from the spec (bg: `#0d1117`, card: `#161b22`, etc.) to the Tailwind config `extend.colors`.

- [ ] **Step 2: Update `frontend/app/globals.css`**

Set CSS variables for shadcn/ui dark theme matching the spec's color palette.

- [ ] **Step 3: Create `frontend/components/layout/Header.tsx`**

```tsx
import Link from "next/link";

export function Header() {
  return (
    <header className="border-b border-[#30363d] bg-[#161b22]">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
        <Link href="/" className="text-lg font-bold text-[#f0f6fc]">
          HN Trend Dashboard
        </Link>
        <nav className="flex gap-4">
          <Link href="/" className="text-sm text-[#f0f6fc]/70 hover:text-[#f0f6fc]">
            Dashboard
          </Link>
          <Link href="/explore" className="text-sm text-[#f0f6fc]/70 hover:text-[#f0f6fc]">
            Explore
          </Link>
        </nav>
      </div>
    </header>
  );
}
```

- [ ] **Step 4: Update `frontend/app/layout.tsx`**

```tsx
import type { Metadata } from "next";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { Header } from "@/components/layout/Header";
import { QueryProvider } from "./query-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "HN Trend Dashboard",
  description: "Hacker News technology trend visualization",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0d1117] text-[#f0f6fc]">
        <NuqsAdapter>
          <QueryProvider>
            <Header />
            {children}
          </QueryProvider>
        </NuqsAdapter>
      </body>
    </html>
  );
}
```

Create `frontend/app/query-provider.tsx`:

```tsx
"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

export function QueryProvider({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(() => new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5 * 60 * 1000,
        retry: false,
      },
    },
  }));
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
```

- [ ] **Step 5: Verify dev server runs**

Run: `cd frontend && npm run dev`
Expected: Page renders with Header at `http://localhost:3000`.

- [ ] **Step 6: Commit**

```bash
git add frontend/
git commit -m "feat(frontend): add layout with Header, dark theme, NuqsAdapter"
```

---

## Task 14: Dashboard page — StatsBar + TrendingTable

**Files:**
- Create: `frontend/app/(dashboard)/page.tsx`
- Create: `frontend/app/(dashboard)/loading.tsx`
- Create: `frontend/app/(dashboard)/_components/StatsBar.tsx`
- Create: `frontend/app/(dashboard)/_components/TrendingTable.tsx`
- Create: `frontend/components/charts/Sparkline.tsx`

- [ ] **Step 1: Create SVG `Sparkline.tsx`**

```tsx
"use client";

interface SparklineProps {
  data: number[];
  width?: number;
  height?: number;
  color?: string;
}

export function Sparkline({ data, width = 80, height = 24, color = "#58a6ff" }: SparklineProps) {
  if (data.length < 2) return null;

  const max = Math.max(...data);
  const min = Math.min(...data);
  const range = max - min || 1;

  const points = data.map((v, i) => {
    const x = (i / (data.length - 1)) * width;
    const y = height - ((v - min) / range) * height;
    return `${x},${y}`;
  });

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
      <polyline fill="none" stroke={color} strokeWidth={1.5} points={points.join(" ")} />
    </svg>
  );
}
```

- [ ] **Step 2: Create `StatsBar.tsx`**

Server Component that receives stats data via props and renders 4 cards using shadcn/ui Card.

- [ ] **Step 3: Create `TrendingTable.tsx`**

```tsx
"use client";

import { useQuery } from "@tanstack/react-query";
import { useQueryState } from "nuqs";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Sparkline } from "@/components/charts/Sparkline";
import { fetchTrending } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import type { TrendingKeyword, ApiResponse, TrendingData } from "@/lib/types";

const PERIODS = ["7d", "30d", "90d", "1y"] as const;
const DIRECTION_STYLES = {
  up: { color: "#3fb950", label: "▲", bg: "bg-green-500/10" },
  down: { color: "#f85149", label: "▼", bg: "bg-red-500/10" },
  stable: { color: "#d29922", label: "→", bg: "bg-yellow-500/10" },
  new: { color: "#58a6ff", label: "NEW", bg: "bg-blue-500/10" },
} as const;

interface Props {
  initialData: TrendingData;
  initialPeriod?: string;
}

export function TrendingTable({ initialData, initialPeriod = "7d" }: Props) {
  const [period, setPeriod] = useQueryState("period", { defaultValue: initialPeriod });

  const { data, isLoading } = useQuery({
    queryKey: queryKeys.trending(period),
    queryFn: () => fetchTrending(period),
    initialData: period === initialPeriod ? { data: initialData, meta: {} as any } : undefined,
    staleTime: 5 * 60 * 1000,
  });

  const keywords = data?.data.keywords ?? [];

  return (
    <Card className="border-[#30363d] bg-[#161b22] p-4">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-[#f0f6fc]">Trending Keywords</h2>
        <Tabs value={period} onValueChange={(v) => setPeriod(v)}>
          <TabsList>
            {PERIODS.map((p) => (
              <TabsTrigger key={p} value={p}>{p}</TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>
      {isLoading ? (
        <div className="text-[#f0f6fc]/50">Loading...</div>
      ) : keywords.length === 0 ? (
        <div className="text-[#f0f6fc]/50">Data is being prepared...</div>
      ) : (
        <table className="w-full text-sm text-[#f0f6fc]">
          <thead>
            <tr className="border-b border-[#30363d] text-[#f0f6fc]/50">
              <th className="py-2 text-left">Keyword</th>
              <th className="py-2 text-right">Posts</th>
              <th className="py-2 text-right">Change</th>
              <th className="py-2 text-right">Trend</th>
            </tr>
          </thead>
          <tbody>
            {keywords.map((kw: TrendingKeyword) => {
              const style = DIRECTION_STYLES[kw.direction as keyof typeof DIRECTION_STYLES] ?? DIRECTION_STYLES.stable;
              return (
                <tr key={kw.keyword} className="border-b border-[#30363d]/50">
                  <td className="py-2 font-medium">{kw.keyword}</td>
                  <td className="py-2 text-right">{kw.post_count.toLocaleString()}</td>
                  <td className="py-2 text-right">
                    <Badge className={style.bg} style={{ color: style.color }}>
                      {style.label} {kw.change_pct !== null ? `${kw.change_pct > 0 ? "+" : ""}${kw.change_pct}%` : ""}
                    </Badge>
                  </td>
                  <td className="py-2 text-right">
                    <Sparkline data={kw.sparkline} color={style.color} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Card>
  );
}
```

- [ ] **Step 4: Create Dashboard `page.tsx`**

```tsx
import { Suspense } from "react";
import { StatsBar } from "./_components/StatsBar";
import { TrendingTable } from "./_components/TrendingTable";
import { Skeleton } from "@/components/ui/skeleton";

const API_BASE = process.env.API_URL || "http://localhost:8000";

async function getInitialData() {
  const [statsRes, trendingRes] = await Promise.all([
    fetch(`${API_BASE}/api/stats`, { next: { revalidate: 3600 } }),
    fetch(`${API_BASE}/api/trending?period=7d`, { next: { revalidate: 3600 } }),
  ]);
  return {
    stats: await statsRes.json(),
    trending: await trendingRes.json(),
  };
}

export default async function DashboardPage() {
  const { stats, trending } = await getInitialData();
  return (
    <main className="mx-auto max-w-7xl px-4 py-6 space-y-6">
      <Suspense fallback={<Skeleton className="h-24 w-full" />}>
        <StatsBar data={stats.data} />
      </Suspense>
      <Suspense fallback={<Skeleton className="h-96 w-full" />}>
        <TrendingTable initialData={trending.data} initialPeriod="7d" />
      </Suspense>
    </main>
  );
}
```

- [ ] **Step 5: Create `loading.tsx`**

```tsx
import { Skeleton } from "@/components/ui/skeleton";

export default function DashboardLoading() {
  return (
    <main className="mx-auto max-w-7xl px-4 py-6 space-y-6">
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-96 w-full" />
    </main>
  );
}
```

- [ ] **Step 6: Verify dashboard renders with backend running**

Run (terminal 1): `cd backend && uvicorn app:app --reload`
Run (terminal 2): `cd frontend && npm run dev`
Expected: Dashboard shows stats and trending (empty data if batch not run).

- [ ] **Step 7: Commit**

```bash
git add frontend/app/\(dashboard\)/ frontend/components/charts/Sparkline.tsx
git commit -m "feat(frontend): add Dashboard page with StatsBar, TrendingTable, Sparkline"
```

---

## Task 15: Explore page — SearchForm + Charts

**Files:**
- Create: `frontend/app/explore/page.tsx`
- Create: `frontend/app/explore/_components/SearchForm.tsx`
- Create: `frontend/app/explore/_components/SearchResults.tsx`
- Create: `frontend/app/explore/_components/TrendChart.tsx`

- [ ] **Step 1: Create `TrendChart.tsx`**

`"use client"` component using Recharts `LineChart` wrapped in `dynamic(() => import(...), { ssr: false })`. Renders post count or avg score time series with multiple keyword lines color-coded.

- [ ] **Step 2: Create `SearchForm.tsx`**

`"use client"` component using nuqs `useQueryStates` to manage URL state for `keywords`, `start_year`, `end_year`, `granularity`. Renders:
- 5 keyword inputs (shadcn/ui Input)
- Year range slider (shadcn/ui Slider)
- Granularity radio (yearly/monthly)
- Search button

- [ ] **Step 3: Create `SearchResults.tsx`**

`"use client"` component that:
- Reads URL state from nuqs
- Uses TanStack Query `useQueries` to fetch each keyword independently
- Shows per-keyword loading state ("AI: Loading... | LLM: Done")
- On partial failure: shows success results + error badges for failed keywords
- TanStack Query config: `staleTime: 5min`, `retry: 0` for 400/503/504
- Renders two `TrendChart` instances (post count + avg score)

- [ ] **Step 4: Create Explore `page.tsx`**

```tsx
import { Metadata } from "next";
import { SearchForm } from "./_components/SearchForm";
import { SearchResults } from "./_components/SearchResults";

type Props = { searchParams: Promise<{ keywords?: string }> };

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const params = await searchParams;
  const kw = params.keywords;
  const title = kw ? `${kw} trend on Hacker News` : "Explore HN Trends";
  return {
    title,
    openGraph: { title },
  };
}

export default function ExplorePage() {
  return (
    <main className="mx-auto max-w-7xl px-4 py-6 space-y-6">
      <SearchForm />
      <SearchResults />
    </main>
  );
}
```

- [ ] **Step 5: Verify explore page works end-to-end**

Run both backend and frontend. Navigate to `/explore`, enter "AI", click search.
Expected: Charts render with data from the backend.

- [ ] **Step 6: Commit**

```bash
git add frontend/app/explore/
git commit -m "feat(frontend): add Explore page with SearchForm, SearchResults, TrendChart"
```

---

## Task 16: Rate limiting + final backend wiring

**Files:**
- Modify: `backend/app.py`

- [ ] **Step 1: Add slowapi rate limiting to `/api/search`**

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
```

Add `@limiter.limit("10/minute")` to the search endpoint. Add `Retry-After` header handling.

- [ ] **Step 2: Verify rate limiting works**

Run: `cd backend && for i in $(seq 1 12); do curl -s -o /dev/null -w "%{http_code}\n" "http://localhost:8000/api/search?keywords=ai"; done`
Expected: First 10 return 200, last 2 return 429.

- [ ] **Step 3: Commit**

```bash
git add backend/app.py
git commit -m "feat(backend): add rate limiting to /api/search"
```

---

## Task 17: today/ partition verification

**Files:**
- None (manual verification step)

- [ ] **Step 1: Run verification query**

```bash
cd backend && python -c "
import duckdb
conn = duckdb.connect()
conn.execute('INSTALL httpfs; LOAD httpfs;')
try:
    result = conn.execute(\"SELECT * FROM read_parquet('hf://datasets/open-index/hacker-news/today/*/*.parquet') LIMIT 5\").fetchall()
    print('today/ partition EXISTS:', len(result), 'rows')
except Exception as e:
    print('today/ partition NOT FOUND:', e)
conn.close()
"
```

- [ ] **Step 2: If today/ does NOT exist**

Update the spec and batch builder to remove `7d` and `30d` periods or implement the fallback strategy described in the spec.

- [ ] **Step 3: Document the result**

Update the spec with the verification result and any changes made.

- [ ] **Step 4: Commit if changes were made**

---

## Task 18: End-to-end smoke test

- [ ] **Step 1: Run batch to populate data**

Run: `cd backend && python -m hn_dashboard.batch.cli build-cache`

- [ ] **Step 2: Start backend**

Run: `cd backend && uvicorn app:app --reload`

- [ ] **Step 3: Verify all API endpoints**

```bash
curl http://localhost:8000/api/health
curl http://localhost:8000/api/stats
curl http://localhost:8000/api/trending
curl "http://localhost:8000/api/search?keywords=ai&start_year=2020&end_year=2025"
```

- [ ] **Step 4: Start frontend and verify pages**

Run: `cd frontend && npm run dev`
Open `http://localhost:3000` — Dashboard renders.
Open `http://localhost:3000/explore` — Search works.

- [ ] **Step 5: Commit any fixes**

---

## Task 19: Cleanup and .gitignore update

- [ ] **Step 1: Update `.gitignore`**

Add entries for:
```
backend/data/
backend/.duckdb_extensions/
frontend/node_modules/
frontend/.next/
```

- [ ] **Step 2: Final commit**

```bash
git add .gitignore
git commit -m "chore: update .gitignore for v2 project structure"
```
