"""Tests for hn_dashboard.batch.builder.compute_trending_from_counts."""

import pytest

from hn_dashboard.batch.builder import compute_trending_from_counts


class TestComputeTrendingFromCounts:
    """Tests for compute_trending_from_counts."""

    # ------------------------------------------------------------------
    # Basic computation: change_pct and direction
    # ------------------------------------------------------------------

    def test_trending_up_above_10pct(self):
        """change_pct > 10 yields direction 'up'."""
        result = compute_trending_from_counts(
            current={"rust": 110},
            previous={"rust": 100},
            sparklines={"rust": [100, 105, 110]},
        )
        assert len(result) == 1
        entry = result[0]
        assert entry["keyword"] == "rust"
        assert entry["post_count"] == 110
        assert entry["change_pct"] == pytest.approx(10.0, abs=0.1)
        # Exactly 10.0 is NOT > 10, so direction is "stable"
        assert entry["direction"] == "stable"

    def test_trending_up_strictly_above_10pct(self):
        """change_pct > 10 strictly yields direction 'up'."""
        result = compute_trending_from_counts(
            current={"rust": 120},
            previous={"rust": 100},
            sparklines={"rust": [100, 110, 120]},
        )
        assert result[0]["change_pct"] == pytest.approx(20.0, abs=0.1)
        assert result[0]["direction"] == "up"

    def test_trending_down_below_minus_10pct(self):
        """change_pct < -10 yields direction 'down'."""
        result = compute_trending_from_counts(
            current={"python": 85},
            previous={"python": 100},
            sparklines={"python": [100, 90, 85]},
        )
        assert result[0]["change_pct"] == pytest.approx(-15.0, abs=0.1)
        assert result[0]["direction"] == "down"

    def test_stable_within_10pct_positive(self):
        """change_pct between 0 and 10 (inclusive) yields direction 'stable'."""
        result = compute_trending_from_counts(
            current={"go": 108},
            previous={"go": 100},
            sparklines={"go": [100, 104, 108]},
        )
        assert result[0]["change_pct"] == pytest.approx(8.0, abs=0.1)
        assert result[0]["direction"] == "stable"

    def test_stable_within_10pct_negative(self):
        """change_pct between -10 and 0 yields direction 'stable'."""
        result = compute_trending_from_counts(
            current={"go": 93},
            previous={"go": 100},
            sparklines={"go": [100, 97, 93]},
        )
        assert result[0]["change_pct"] == pytest.approx(-7.0, abs=0.1)
        assert result[0]["direction"] == "stable"

    def test_stable_at_exactly_minus_10pct(self):
        """change_pct of exactly -10.0 is 'stable' (boundary: < -10 → down)."""
        result = compute_trending_from_counts(
            current={"go": 90},
            previous={"go": 100},
            sparklines={"go": [100, 95, 90]},
        )
        assert result[0]["change_pct"] == pytest.approx(-10.0, abs=0.1)
        assert result[0]["direction"] == "stable"

    # ------------------------------------------------------------------
    # "new" direction when previous = 0
    # ------------------------------------------------------------------

    def test_new_direction_when_previous_zero(self):
        """When previous count is 0, change_pct is None and direction is 'new'."""
        result = compute_trending_from_counts(
            current={"claude": 50},
            previous={},
            sparklines={"claude": [0, 0, 50]},
        )
        assert result[0]["direction"] == "new"
        assert result[0]["change_pct"] is None

    def test_new_direction_with_explicit_zero_previous(self):
        """Explicit previous value of 0 also yields 'new'."""
        result = compute_trending_from_counts(
            current={"gemini": 30},
            previous={"gemini": 0},
            sparklines={"gemini": [0, 10, 30]},
        )
        assert result[0]["direction"] == "new"
        assert result[0]["change_pct"] is None

    # ------------------------------------------------------------------
    # Filtering: min_count
    # ------------------------------------------------------------------

    def test_filters_below_min_count(self):
        """Keywords with post_count < min_count are excluded."""
        result = compute_trending_from_counts(
            current={"rare": 3, "common": 100},
            previous={"rare": 1, "common": 80},
            sparklines={"rare": [1, 2, 3], "common": [80, 90, 100]},
            min_count=5,
        )
        keywords = [r["keyword"] for r in result]
        assert "rare" not in keywords
        assert "common" in keywords

    def test_exactly_min_count_is_included(self):
        """Keywords with post_count == min_count are included."""
        result = compute_trending_from_counts(
            current={"borderline": 5},
            previous={"borderline": 4},
            sparklines={"borderline": [4, 4, 5]},
            min_count=5,
        )
        assert len(result) == 1
        assert result[0]["keyword"] == "borderline"

    def test_filters_all_below_min_count_returns_empty(self):
        """If all keywords are below min_count, returns empty list."""
        result = compute_trending_from_counts(
            current={"a": 1, "b": 2},
            previous={"a": 1, "b": 2},
            sparklines={"a": [1], "b": [2]},
            min_count=5,
        )
        assert result == []

    # ------------------------------------------------------------------
    # Sorting: non-null change_pct descending, nulls last
    # ------------------------------------------------------------------

    def test_sorted_by_change_pct_descending(self):
        """Results are sorted by change_pct descending."""
        result = compute_trending_from_counts(
            current={"a": 150, "b": 130, "c": 110},
            previous={"a": 100, "b": 100, "c": 100},
            sparklines={"a": [], "b": [], "c": []},
        )
        pcts = [r["change_pct"] for r in result]
        assert pcts == sorted(pcts, reverse=True)

    def test_nulls_last_in_sorting(self):
        """'new' keywords (change_pct=None) are sorted after non-null ones."""
        result = compute_trending_from_counts(
            current={"existing": 200, "brand_new": 50},
            previous={"existing": 100},
            sparklines={"existing": [], "brand_new": []},
        )
        keywords = [r["keyword"] for r in result]
        assert keywords[0] == "existing"
        assert keywords[-1] == "brand_new"

    def test_multiple_new_keywords_at_end(self):
        """Multiple 'new' keywords all appear after those with change_pct."""
        result = compute_trending_from_counts(
            current={"old": 100, "new1": 20, "new2": 30},
            previous={"old": 80},
            sparklines={"old": [], "new1": [], "new2": []},
        )
        non_null = [r for r in result if r["change_pct"] is not None]
        null_entries = [r for r in result if r["change_pct"] is None]
        # Non-null entries come first
        for i, entry in enumerate(result):
            if entry["change_pct"] is None:
                # All subsequent entries should also be None
                for remaining in result[i:]:
                    assert remaining["change_pct"] is None
                break

    # ------------------------------------------------------------------
    # Limiting: max_results
    # ------------------------------------------------------------------

    def test_limits_to_max_results(self):
        """Results are capped at max_results."""
        current = {f"kw{i}": 10 + i for i in range(100)}
        previous = {f"kw{i}": 5 for i in range(100)}
        sparklines = {f"kw{i}": [] for i in range(100)}
        result = compute_trending_from_counts(
            current=current,
            previous=previous,
            sparklines=sparklines,
            max_results=50,
        )
        assert len(result) <= 50

    def test_fewer_than_max_results_returns_all(self):
        """When total keywords < max_results, all are returned."""
        result = compute_trending_from_counts(
            current={"a": 10, "b": 20},
            previous={"a": 8, "b": 15},
            sparklines={"a": [], "b": []},
            max_results=50,
        )
        assert len(result) == 2

    def test_max_results_zero_returns_empty(self):
        """max_results=0 returns empty list."""
        result = compute_trending_from_counts(
            current={"a": 100},
            previous={"a": 50},
            sparklines={"a": []},
            max_results=0,
        )
        assert result == []

    # ------------------------------------------------------------------
    # Output structure
    # ------------------------------------------------------------------

    def test_result_contains_required_keys(self):
        """Each result dict has the expected keys."""
        result = compute_trending_from_counts(
            current={"python": 200},
            previous={"python": 150},
            sparklines={"python": [150, 175, 200]},
        )
        assert len(result) == 1
        entry = result[0]
        assert set(entry.keys()) == {"keyword", "post_count", "change_pct", "direction", "sparkline"}

    def test_sparkline_is_passed_through(self):
        """Sparkline data from input is present in output."""
        sparkline_data = [10, 20, 30, 40, 50]
        result = compute_trending_from_counts(
            current={"rust": 50},
            previous={"rust": 10},
            sparklines={"rust": sparkline_data},
        )
        assert result[0]["sparkline"] == sparkline_data

    def test_change_pct_rounded_to_one_decimal(self):
        """change_pct is rounded to 1 decimal place."""
        result = compute_trending_from_counts(
            current={"kw": 133},
            previous={"kw": 100},
            sparklines={"kw": []},
        )
        # 33 / 100 * 100 = 33.0
        assert result[0]["change_pct"] == 33.0

    def test_change_pct_rounding(self):
        """change_pct with fractional result is rounded to 1 decimal."""
        # (107 - 100) / 100 * 100 = 7.0
        result = compute_trending_from_counts(
            current={"kw": 107},
            previous={"kw": 100},
            sparklines={"kw": []},
        )
        assert result[0]["change_pct"] == 7.0

    def test_change_pct_precise_rounding(self):
        """Fractional change_pct is rounded correctly to 1 decimal."""
        # (103 - 97) / 97 * 100 = 6.18556...  → rounded to 6.2
        result = compute_trending_from_counts(
            current={"kw": 103},
            previous={"kw": 97},
            sparklines={"kw": []},
        )
        assert result[0]["change_pct"] == pytest.approx(6.2, abs=0.05)

    # ------------------------------------------------------------------
    # Edge cases
    # ------------------------------------------------------------------

    def test_empty_inputs_returns_empty_list(self):
        """All-empty inputs return an empty list."""
        result = compute_trending_from_counts(
            current={},
            previous={},
            sparklines={},
        )
        assert result == []

    def test_keyword_not_in_sparklines_uses_empty_list(self):
        """Missing sparkline entry defaults to empty list."""
        result = compute_trending_from_counts(
            current={"kw": 100},
            previous={"kw": 50},
            sparklines={},
        )
        assert result[0]["sparkline"] == []

    def test_keywords_in_previous_but_not_current_are_ignored(self):
        """Keywords only in previous (not current) are not included."""
        result = compute_trending_from_counts(
            current={"active": 100},
            previous={"active": 80, "dead": 50},
            sparklines={"active": []},
        )
        keywords = [r["keyword"] for r in result]
        assert "dead" not in keywords
        assert "active" in keywords
