"""Insights Deep Dive - Your Genres.

Top genres by how much you played them (genre tags come from the primary artist
via the enrichment pipeline). Hidden until artist_genres has data.
"""
from __future__ import annotations

from ..base import Slide, register, num

SQL = """
WITH g AS (
  SELECT explode(artist_genres) AS genre
  FROM spotify_dash.spotify.streams_full
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
    AND artist_genres IS NOT NULL
)
SELECT genre, COUNT(*) AS plays,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
FROM g
WHERE genre IS NOT NULL
GROUP BY genre
ORDER BY plays DESC, genre ASC
LIMIT 8
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    rows = [r for r in results["main"] if r.get("genre")]  # belt-and-suspenders vs null genres
    if not rows:
        return None  # no genre tags yet -> hide
    bars = [{"label": r.get("genre"), "pct": num(r.get("pct"))} for r in rows]
    top = rows[0].get("genre")
    return {
        "headline": f"Your sound is {top}",
        "bars": bars,
        "caption": "share of your genre-tagged plays",
        "recap": {"label": "Top genre", "value": top},
    }


register(Slide(
    id="your_genres",
    kind="bars",
    category="insights_deep_dive",
    title="Your genres",
    subtitle="The styles you actually live in",
    order=110,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
    counts_in_badge=False,  # needs artist_genres (0 rows now) — not live yet
))
