"""Insights Deep Dive - Music Age.

How old the music you play is (release years from the enrichment pipeline),
play-weighted, with a decade breakdown.

ROBUSTNESS: a play-weighted "average release year" is only trustworthy when release
dates cover a meaningful share of the plays in the window. We compute coverage
(plays with a known release year / total plays) and hide the slide below
MIN_COVERAGE — a thin slice of enriched tracks would skew the average. The slide
reappears automatically once the enrichment pipeline raises release-date coverage.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num

# Require release dates for at least this share of the window's plays before showing.
MIN_COVERAGE = 0.40

STATS_SQL = """
SELECT
  ROUND(AVG(CASE WHEN release_year > 1900 THEN release_year END), 0) AS avg_year,
  MIN(CASE WHEN release_year > 1900 THEN release_year END)           AS oldest,
  MAX(CASE WHEN release_year > 1900 THEN release_year END)           AS newest,
  SUM(CASE WHEN release_year IS NOT NULL AND release_year > 1900 THEN 1 ELSE 0 END) AS n_year,
  COUNT(*)                                                          AS n_total
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
"""

DECADES_SQL = """
SELECT (release_year - (release_year % 10)) AS decade, COUNT(*) AS plays,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 0) AS pct
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND release_year IS NOT NULL AND release_year > 1900
GROUP BY (release_year - (release_year % 10))
ORDER BY plays DESC, decade ASC
LIMIT 3
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    s = first_row(results["stats"])
    if not s:
        return None
    n_year = num(s.get("n_year"))
    n_total = num(s.get("n_total"))
    # Hide unless release dates cover a robust share of plays (else the average is
    # built from a thin, non-representative slice of the catalog).
    if not n_year or not n_total or (n_year / n_total) < MIN_COVERAGE:
        return None
    avg_year = int(num(s.get("avg_year")))
    stats = [{"label": f"from the {int(num(d.get('decade')))}s", "value": f"{int(num(d.get('pct')))}%"}
             for d in results["decades"]]
    return {
        # value as a string: it's a year, not a quantity — the stat renderer count-up
        # animation + thousands separator ("2,018") only make sense for counts.
        "hero": {"label": "Your music's average release year", "value": str(avg_year), "unit": "— that's the era you live in"},
        "stats": stats,
        # Oldest and newest on two separate lines, one on top of the other.
        "footnote": [
            f"Oldest: {int(num(s.get('oldest')))}",
            f"Newest: {int(num(s.get('newest')))}",
        ],
        "recap": {"label": "Avg release year", "value": str(avg_year)},
    }


register(Slide(
    id="music_age",
    kind="stat",
    category="insights_deep_dive",
    title="Music age",
    subtitle="Are you living in the past or the now?",
    order=40,
    queries={"stats": STATS_SQL, "decades": DECADES_SQL},
    transform=transform,
    hide_when_empty=True,
    counts_in_badge=False,  # gated on release-year coverage (~2.4% now) — not live yet
))
