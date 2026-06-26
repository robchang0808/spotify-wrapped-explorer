"""Music in Motion - Seasonal Soundtrack.

The top artist and top track for each season within the trailing year
(Winter = Dec/Jan/Feb, Spring = Mar/Apr/May, Summer = Jun/Jul/Aug, Fall = Sep/Oct/Nov).
"""
from __future__ import annotations

from ..base import Slide, register, num, season_case_sql, SEASON_ORDER

SQL = f"""
WITH base AS (
  SELECT
    {season_case_sql()} AS season,
    artist_name, track_name, engagement_tier
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND content_type = 'track'
    AND artist_name IS NOT NULL AND track_name IS NOT NULL
),
-- Top artist / top track rank by PLAY COUNT, counting only plays >30s (the ranking rule).
art AS (
  SELECT season, artist_name AS top_artist,
    ROW_NUMBER() OVER (PARTITION BY season ORDER BY COUNT(*) DESC, artist_name ASC) AS rn
  FROM base WHERE engagement_tier IN ('partial', 'full') GROUP BY season, artist_name
),
-- Top track by SONG identity (name + artist), so same-titled songs by different
-- artists don't merge, and we carry the track's OWN artist for honest attribution.
trk AS (
  SELECT season, track_name AS top_track, artist_name AS track_artist,
    ROW_NUMBER() OVER (PARTITION BY season ORDER BY COUNT(*) DESC, track_name ASC) AS rn
  FROM base WHERE engagement_tier IN ('partial', 'full') GROUP BY season, track_name, artist_name
),
-- Per-season hours is a TOTAL: keep ALL non-ghost plays and INCLUDE podcasts (no
-- content_type filter), so it agrees with year_in_motion / busiest_quietest_month.
hrs AS (
  SELECT {season_case_sql()} AS season, ROUND(SUM(ms_played) / 3600000.0, 1) AS hours
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  GROUP BY {season_case_sql()}
)
SELECT h.season, a.top_artist, t.top_track, t.track_artist, h.hours
FROM hrs h
LEFT JOIN art a ON h.season = a.season AND a.rn = 1
LEFT JOIN trk t ON h.season = t.season AND t.rn = 1
"""

def transform(results: dict[str, list[dict]]) -> dict:
    rows = sorted(results["main"], key=lambda r: SEASON_ORDER.get(r.get("season"), 9))
    items = [{
        "title": r.get("season"),
        "subtitle": f"Top artist: {r.get('top_artist')}",
        "footnote": f"Top song: “{r.get('top_track')}” — {r.get('track_artist')}",
        "metric": f"{num(r.get('hours'))}",
        "metric_unit": "hrs",
    } for r in rows]
    top = max(results["main"], key=lambda r: num(r.get("hours")), default=None)
    return {
        "items": items,
        "headline": "Your seasonal soundtrack",
        "recap": {"label": "Top season", "value": top.get("season")} if top else None,
    }


register(Slide(
    id="seasonal_soundtrack",
    kind="top_list",
    category="music_in_motion",
    title="Seasonal soundtrack",
    subtitle="The sound of each season this year",
    order=60,
    queries={"main": SQL},
    transform=transform,
))
