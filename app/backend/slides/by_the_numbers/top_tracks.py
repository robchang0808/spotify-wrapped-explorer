"""By The Numbers - Top Tracks (ranked by play count). Uses the shared ``top_list`` kind."""
from __future__ import annotations

from ..base import Slide, register, commafy, num

SQL = """
WITH track_day_stats AS (
  SELECT track_name, artist_name, album_name, spotify_track_uri, date,
    SUM(ms_played) / 60000.0 AS minutes_played_on_day
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND content_type = 'track' AND track_name IS NOT NULL   -- exclude podcasts / null-name rows
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
  GROUP BY track_name, artist_name, album_name, spotify_track_uri, date
),
track_max_day AS (
  SELECT track_name, artist_name, album_name, spotify_track_uri,
    date AS max_played_day, minutes_played_on_day AS max_played_day_minutes,
    ROW_NUMBER() OVER (
      PARTITION BY track_name, artist_name, album_name, spotify_track_uri
      ORDER BY minutes_played_on_day DESC, date ASC) AS rn
  FROM track_day_stats
)
SELECT
  t.track_name, t.artist_name, t.album_name,
  COUNT(*)                             AS play_count,
  ROUND(SUM(t.ms_played) / 60000.0, 1) AS total_minutes,
  SUM(CASE WHEN t.end_reason_clean = 'completed' THEN 1 ELSE 0 END) AS full_listens,
  m.max_played_day,
  ROUND(m.max_played_day_minutes, 1)   AS max_played_day_minutes
FROM spotify_dash.spotify.streaming_history_clean t
LEFT JOIN track_max_day m
  ON t.track_name = m.track_name AND t.artist_name = m.artist_name
  AND t.album_name = m.album_name AND t.spotify_track_uri = m.spotify_track_uri
  AND m.rn = 1
WHERE t.date BETWEEN :start_date AND :end_date
  AND t.content_type = 'track' AND t.track_name IS NOT NULL   -- exclude podcasts / null-name rows
  AND t.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
GROUP BY t.track_name, t.artist_name, t.album_name, t.spotify_track_uri,
         m.max_played_day, m.max_played_day_minutes
ORDER BY play_count DESC, total_minutes DESC, t.track_name ASC
LIMIT 5
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = []
    for i, r in enumerate(rows, start=1):
        items.append({
            "rank": i,
            "title": r.get("track_name"),
            "subtitle": r.get("artist_name"),
            "metric": commafy(r.get("play_count")),
            "metric_unit": "plays",
            "footnote": f"{commafy(int(round(num(r.get('total_minutes')))))} min total",
        })
    top = rows[0] if rows else None
    return {
        "items": items,
        "headline": (f"On repeat: \"{top['track_name']}\"" if top
                     else "No tracks in this window"),
        "recap": {"label": "Top track", "value": top["track_name"]} if top else None,
    }


register(Slide(
    id="top_tracks",
    kind="top_list",
    category="by_the_numbers",
    title="Your top tracks",
    subtitle="The songs you could not get enough of",
    order=30,
    queries={"main": SQL},
    transform=transform,
))
