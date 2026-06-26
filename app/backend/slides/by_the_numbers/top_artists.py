"""By The Numbers - Top Artists (ranked by play count).

Emits the shared ``top_list`` payload, so it reuses the same frontend renderer as
Top Tracks and Top Albums.
"""
from __future__ import annotations

from ..base import Slide, register, commafy, pretty_date

SQL = """
WITH artist_day_stats AS (
  SELECT artist_name, date, SUM(ms_played) / 60000.0 AS minutes_played_on_day
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date AND artist_name IS NOT NULL
    AND engagement_tier IN ('partial', 'full')   -- keep "biggest day" consistent with the >30s ranking
  GROUP BY artist_name, date
),
artist_max_day AS (
  SELECT artist_name, date AS max_engaged_day,
    minutes_played_on_day AS max_engaged_day_minutes,
    ROW_NUMBER() OVER (PARTITION BY artist_name
                       ORDER BY minutes_played_on_day DESC, date ASC) AS rn
  FROM artist_day_stats
)
SELECT
  a.artist_name,
  ROUND(SUM(a.ms_played) / 3600000.0, 1) AS hours_played,
  ROUND(SUM(a.ms_played) / 60000.0, 1)   AS minutes_played,
  COUNT(*)                               AS total_plays,
  COUNT(DISTINCT a.spotify_track_uri)    AS unique_tracks,
  m.max_engaged_day,
  ROUND(m.max_engaged_day_minutes, 1)    AS max_engaged_day_minutes
FROM spotify_dash.spotify.streaming_history_clean a
LEFT JOIN artist_max_day m ON a.artist_name = m.artist_name AND m.rn = 1
WHERE a.date BETWEEN :start_date AND :end_date
  AND a.artist_name IS NOT NULL
  AND a.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
GROUP BY a.artist_name, m.max_engaged_day, m.max_engaged_day_minutes
ORDER BY total_plays DESC, minutes_played DESC, a.artist_name ASC
LIMIT 5
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = []
    for i, r in enumerate(rows, start=1):
        peak = pretty_date(r.get("max_engaged_day"))
        items.append({
            "rank": i,
            "title": r.get("artist_name"),
            "subtitle": f"{commafy(r.get('minutes_played'))} min · "
                        f"{commafy(r.get('unique_tracks'))} tracks",
            "metric": commafy(r.get("total_plays")),
            "metric_unit": "plays",
            "footnote": (f"Biggest Listening Day: {peak}" if peak else None),
        })
    top = rows[0]["artist_name"] if rows else None
    return {
        "items": items,
        "headline": f"Your #1 artist was {top}" if top else "No artists in this window",
        "recap": {"label": "Top artist", "value": top} if top else None,
    }


register(Slide(
    id="top_artists",
    kind="top_list",
    category="by_the_numbers",
    title="Your top artists",
    subtitle="Who you spend the most time with",
    order=20,
    queries={"main": SQL},
    transform=transform,
))
