"""Music in Motion - Top Artist, Month by Month.

The #1 artist (by play count) for each month of the trailing year. Reuses the
`top_list` renderer with no rank chip (it's a chronological timeline, not a ranking).
"""
from __future__ import annotations

from ..base import Slide, register, commafy, pretty_month

SQL = """
WITH monthly AS (
  SELECT DATE_TRUNC('MONTH', date) AS month, artist_name,
         COUNT(*) AS plays
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
    AND artist_name IS NOT NULL
  GROUP BY DATE_TRUNC('MONTH', date), artist_name
),
ranked AS (
  SELECT month, artist_name, plays,
    ROW_NUMBER() OVER (PARTITION BY month ORDER BY plays DESC, artist_name ASC) AS rn
  FROM monthly
)
SELECT month, artist_name, plays
FROM ranked WHERE rn = 1
ORDER BY month
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = [{
        "title": r.get("artist_name"),
        "subtitle": pretty_month(r.get("month")),
        "metric": commafy(r.get('plays')),
        "metric_unit": "plays",
    } for r in rows]
    latest = rows[-1]["artist_name"] if rows else None
    return {
        "items": items,
        "headline": "Your soundtrack, month by month",
        "recap": {"label": "Latest month's #1", "value": latest} if latest else None,
    }


register(Slide(
    id="top_artist_monthly",
    kind="top_list",
    category="music_in_motion",
    title="Month by month",
    subtitle="Who topped each month of your year",
    order=30,
    queries={"main": SQL},
    transform=transform,
))
