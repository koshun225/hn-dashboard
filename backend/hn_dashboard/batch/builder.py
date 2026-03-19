"""Batch builder utilities for the HN Trend Dashboard.

Provides computation of trending keyword data from raw post counts,
transforming current/previous period counts and sparkline data into
ranked trending results suitable for storage in the CacheStore.
"""

from __future__ import annotations


def compute_trending_from_counts(
    current: dict[str, int],
    previous: dict[str, int],
    sparklines: dict[str, list[int]],
    min_count: int = 5,
    max_results: int = 50,
) -> list[dict]:
    """Compute trending keyword entries from period post counts.

    For each keyword present in ``current``, calculates change percentage
    relative to ``previous``, assigns a trend direction, and attaches the
    sparkline.  Keywords below the minimum count threshold are excluded and
    results are sorted by change percentage descending with new keywords
    (no previous data) placed at the end.

    Args:
        current: Mapping of keyword to post count for the current period.
        previous: Mapping of keyword to post count for the previous period.
        sparklines: Mapping of keyword to sparkline data points (list of ints).
        min_count: Minimum post count for a keyword to be included.
            Keywords with ``post_count < min_count`` are filtered out.
            Defaults to 5.
        max_results: Maximum number of results to return.  Defaults to 50.

    Returns:
        A list of dicts, each containing:

        - ``keyword`` (str): The keyword string.
        - ``post_count`` (int): Post count in the current period.
        - ``change_pct`` (float | None): Percentage change from previous to
          current period, rounded to 1 decimal place.  ``None`` when the
          previous count was 0 (new keyword).
        - ``direction`` (str): One of ``"up"`` (change_pct > 10),
          ``"down"`` (change_pct < -10), ``"stable"`` (-10 <= change_pct <=
          10), or ``"new"`` (no previous data).
        - ``sparkline`` (list[int]): Sparkline data points from ``sparklines``,
          defaulting to an empty list if the keyword is absent.

        Results are sorted by ``change_pct`` descending (non-null values
        first), with ``"new"`` entries (``change_pct=None``) at the end.
        The list is capped at ``max_results`` entries.
    """
    entries: list[dict] = []

    for keyword, post_count in current.items():
        # Apply minimum count filter
        if post_count < min_count:
            continue

        prev_count = previous.get(keyword, 0)

        if prev_count == 0:
            change_pct: float | None = None
            direction = "new"
        else:
            raw_pct = ((post_count - prev_count) / prev_count) * 100
            change_pct = round(raw_pct, 1)
            if change_pct > 10:
                direction = "up"
            elif change_pct < -10:
                direction = "down"
            else:
                direction = "stable"

        entries.append(
            {
                "keyword": keyword,
                "post_count": post_count,
                "change_pct": change_pct,
                "direction": direction,
                "sparkline": sparklines.get(keyword, []),
            }
        )

    # Sort: non-null change_pct descending, nulls (new) at end
    entries.sort(
        key=lambda e: (e["change_pct"] is None, -(e["change_pct"] or 0))
    )

    return entries[:max_results]
