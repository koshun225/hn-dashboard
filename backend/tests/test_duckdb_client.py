"""Tests for hn_dashboard.core.duckdb_client.DuckDBClient."""

from pathlib import Path

import pytest

from hn_dashboard.core.duckdb_client import DuckDBClient

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "test_hn_data.parquet"


@pytest.fixture
def client() -> DuckDBClient:
    """Return a DuckDBClient with no extension directory (local-only)."""
    return DuckDBClient()


# ---------------------------------------------------------------------------
# search_keyword — yearly granularity
# ---------------------------------------------------------------------------


class TestSearchKeywordYearly:
    def test_returns_list_of_dicts(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2023, 2025
        )
        assert isinstance(results, list)
        assert len(results) > 0

    def test_result_has_required_keys(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2023, 2025
        )
        for row in results:
            assert "period" in row
            assert "post_count" in row
            assert "avg_score" in row

    def test_period_is_four_digit_year(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2023, 2025
        )
        for row in results:
            assert len(row["period"]) == 4
            assert row["period"].isdigit()

    def test_ai_keyword_matches_expected_years(self, client: DuckDBClient):
        # Fixture has AI posts in 2023, 2024, 2025
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2023, 2025
        )
        periods = {r["period"] for r in results}
        assert {"2023", "2024", "2025"}.issubset(periods)

    def test_post_count_is_int(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "python", "yearly", 2023, 2025
        )
        for row in results:
            assert isinstance(row["post_count"], int)

    def test_avg_score_is_float(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "python", "yearly", 2023, 2025
        )
        for row in results:
            assert isinstance(row["avg_score"], float)

    def test_year_range_filter_respected(self, client: DuckDBClient):
        # Only request 2023 — should exclude 2024 and 2025 results
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2023, 2023
        )
        for row in results:
            assert row["period"] == "2023"

    def test_results_ordered_by_period(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2023, 2025
        )
        periods = [r["period"] for r in results]
        assert periods == sorted(periods)


# ---------------------------------------------------------------------------
# search_keyword — monthly granularity
# ---------------------------------------------------------------------------


class TestSearchKeywordMonthly:
    def test_returns_list(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "python", "monthly", 2023, 2025
        )
        assert isinstance(results, list)
        assert len(results) > 0

    def test_period_is_yyyy_mm_format(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "python", "monthly", 2023, 2025
        )
        for row in results:
            period = row["period"]
            assert len(period) == 7, f"Expected YYYY-MM, got '{period}'"
            assert period[4] == "-", f"Expected dash at index 4, got '{period}'"
            assert period[:4].isdigit()
            assert period[5:].isdigit()

    def test_monthly_python_matches_fixture(self, client: DuckDBClient):
        # Fixture has Python posts in 2023-12, 2024-11, 2025-04
        results = client.search_keyword(
            str(FIXTURE_PATH), "python", "monthly", 2023, 2025
        )
        periods = {r["period"] for r in results}
        assert {"2023-12", "2024-11", "2025-04"}.issubset(periods)

    def test_results_ordered_by_period(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "react", "monthly", 2023, 2025
        )
        periods = [r["period"] for r in results]
        assert periods == sorted(periods)


# ---------------------------------------------------------------------------
# search_keyword — no results
# ---------------------------------------------------------------------------


class TestSearchKeywordNoResults:
    def test_unknown_keyword_returns_empty_list(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "zig", "yearly", 2023, 2025
        )
        assert results == []

    def test_out_of_range_year_returns_empty_list(self, client: DuckDBClient):
        # Fixture data starts at 2023; querying 2000-2010 returns nothing
        results = client.search_keyword(
            str(FIXTURE_PATH), "AI", "yearly", 2000, 2010
        )
        assert results == []

    def test_empty_results_for_non_matching_monthly(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "golang", "monthly", 2023, 2025
        )
        assert results == []


# ---------------------------------------------------------------------------
# search_keyword — case insensitivity
# ---------------------------------------------------------------------------


class TestSearchKeywordCaseInsensitive:
    def test_uppercase_ai_matches_same_as_lowercase(self, client: DuckDBClient):
        upper = client.search_keyword(str(FIXTURE_PATH), "AI", "yearly", 2023, 2025)
        lower = client.search_keyword(str(FIXTURE_PATH), "ai", "yearly", 2023, 2025)
        assert upper == lower

    def test_mixed_case_keyword(self, client: DuckDBClient):
        mixed = client.search_keyword(
            str(FIXTURE_PATH), "Python", "yearly", 2023, 2025
        )
        lower = client.search_keyword(
            str(FIXTURE_PATH), "python", "yearly", 2023, 2025
        )
        assert mixed == lower

    def test_all_caps_rust(self, client: DuckDBClient):
        upper = client.search_keyword(
            str(FIXTURE_PATH), "RUST", "yearly", 2023, 2025
        )
        lower = client.search_keyword(
            str(FIXTURE_PATH), "rust", "yearly", 2023, 2025
        )
        assert upper == lower


# ---------------------------------------------------------------------------
# search_keyword — LIKE special characters don't crash
# ---------------------------------------------------------------------------


class TestSearchKeywordLikeEscaping:
    def test_percent_in_keyword_does_not_crash(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "100%", "yearly", 2023, 2025
        )
        assert isinstance(results, list)

    def test_underscore_in_keyword_does_not_crash(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "some_thing", "yearly", 2023, 2025
        )
        assert isinstance(results, list)

    def test_backslash_in_keyword_does_not_crash(self, client: DuckDBClient):
        results = client.search_keyword(
            str(FIXTURE_PATH), "back\\slash", "yearly", 2023, 2025
        )
        assert isinstance(results, list)

    def test_all_specials_return_empty_not_exception(self, client: DuckDBClient):
        # "%_\" combination should escape cleanly and match nothing in fixture
        results = client.search_keyword(
            str(FIXTURE_PATH), "%_\\", "yearly", 2023, 2025
        )
        assert results == []


# ---------------------------------------------------------------------------
# health_check_deep
# ---------------------------------------------------------------------------


class TestHealthCheckDeep:
    def test_returns_tuple(self, client: DuckDBClient):
        result = client.health_check_deep(str(FIXTURE_PATH))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_success_is_true_for_valid_parquet(self, client: DuckDBClient):
        success, duration_ms = client.health_check_deep(str(FIXTURE_PATH))
        assert success is True

    def test_duration_ms_is_int(self, client: DuckDBClient):
        success, duration_ms = client.health_check_deep(str(FIXTURE_PATH))
        assert isinstance(duration_ms, int)

    def test_duration_ms_is_non_negative(self, client: DuckDBClient):
        success, duration_ms = client.health_check_deep(str(FIXTURE_PATH))
        assert duration_ms >= 0

    def test_failure_for_nonexistent_path(self, client: DuckDBClient):
        success, duration_ms = client.health_check_deep("/nonexistent/path/data.parquet")
        assert success is False
        assert isinstance(duration_ms, int)
