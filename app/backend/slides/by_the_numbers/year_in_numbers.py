"""By The Numbers - Year in Numbers.

Headline hours listened plus a grid of totals (days of music, active days,
unique artists/tracks/albums, total streams) and the longest gap between listens.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num

SQL = """
SELECT
  ROUND(SUM(ms_played) / 60000.0, 0)     AS total_minutes,
  ROUND(SUM(ms_played) / 3600000.0, 1)   AS total_hours,
  ROUND(SUM(ms_played) / 86400000.0, 1)  AS total_days,
  COUNT(DISTINCT date)                   AS days_with_listening,
  COUNT(DISTINCT artist_name)            AS unique_artists,
  COUNT(DISTINCT spotify_track_uri)      AS unique_tracks,
  COUNT(DISTINCT album_name)             AS unique_albums,
  COUNT(*)                               AS total_streams,
  MAX(gap_days)                          AS max_gap_days
FROM (
  SELECT
    ms_played, date, artist_name, spotify_track_uri, album_name,
    DATEDIFF(date, LAG(date) OVER (ORDER BY date)) AS gap_days
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
)
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    hours = num(r.get("total_hours"))
    return {
        # Headline = total listening time as three stacked figures (minutes/hours/days).
        # Totals INCLUDE podcasts and keep all non-ghost plays (a short listen is still
        # time spent), so this is NOT restricted to the >30s ranking tiers.
        "hero": {"label": "You spent"},
        "hero_stack": [
            {"value": int(num(r.get("total_minutes"))), "unit": "minutes"},
            {"value": hours, "unit": "hours"},
            {"value": num(r.get("total_days")), "unit": "days with music"},
        ],
        "stats": [
            {"label": "days you pressed play", "value": num(r.get("days_with_listening"))},
            {"label": "artists", "value": num(r.get("unique_artists"))},
            {"label": "tracks", "value": num(r.get("unique_tracks"))},
            {"label": "albums", "value": num(r.get("unique_albums"))},
            {"label": "total streams", "value": num(r.get("total_streams"))},
        ],
        "footnote": (
            f"Longest you went without a listen: {num(r.get('max_gap_days'))} days"
            if r.get("max_gap_days") is not None else None
        ),
        "recap": {"label": "Hours listened", "value": f"{hours} hrs"},
    }


register(Slide(
    id="year_in_numbers",
    kind="stat",
    category="by_the_numbers",
    title="Your Listening Totals",
    subtitle="The big picture of your listening",
    order=10,
    queries={"main": SQL},
    transform=transform,
))
