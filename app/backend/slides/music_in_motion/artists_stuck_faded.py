"""Music in Motion - Artists That Stuck vs Faded.

Of the artists you discovered (heard for the FIRST time ever) during the trailing
year, which ones you kept coming back to across many months ("stuck") vs the ones
you played in only a single month ("faded"). Returns every discovered artist; the
transform picks the top "stuck" ones and counts the faded.
"""
from __future__ import annotations

from ..base import Slide, register, num, commafy

SQL = """
WITH first_play AS (
  SELECT artist_name, MIN(ts) AS first_ts
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE engagement_tier IN ('accidental', 'skip', 'partial', 'full')
    AND artist_name IS NOT NULL
  GROUP BY artist_name
),
discovered AS (
  SELECT artist_name FROM first_play WHERE first_ts >= :start_date
)
SELECT
  s.artist_name,
  COUNT(DISTINCT DATE_TRUNC('MONTH', s.date)) AS months_active,
  ROUND(SUM(s.ms_played) / 3600000.0, 1)      AS hours,
  COUNT(*)                                     AS plays
FROM spotify_dash.spotify.streaming_history_clean s
JOIN discovered d ON s.artist_name = d.artist_name
WHERE s.date BETWEEN :start_date AND :end_date
  AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
GROUP BY s.artist_name
ORDER BY months_active DESC, hours DESC, s.artist_name ASC
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    stuck_rows = [r for r in rows if int(num(r.get("months_active"))) >= 2][:10]

    items = [{
        "rank": i,
        "title": r.get("artist_name"),
        "subtitle": f"{num(r.get('hours'))} hrs · {commafy(r.get('plays'))} plays",
        "metric": f"{int(num(r.get('months_active')))}",
        "metric_unit": "months",
    } for i, r in enumerate(stuck_rows, start=1)]

    headline = "New finds that stuck" if items else "No standout new artists this year"

    return {
        "items": items,
        "headline": headline,
        "recap": {"label": "Stuck with you", "value": stuck_rows[0]["artist_name"]} if stuck_rows else None,
    }


register(Slide(
    id="artists_stuck_faded",
    kind="top_list",
    category="music_in_motion",
    title="Artists you discovered",
    subtitle="New artists you kept, and in how many months you played them",
    order=50,
    queries={"main": SQL},
    transform=transform,
))
