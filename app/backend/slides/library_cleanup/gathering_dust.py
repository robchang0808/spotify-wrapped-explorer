"""Library Cleanup - Gathering Dust.

Liked songs you HAVE played in the window but haven't returned to in the longest
time - ranked by oldest last-play. (For the All-time window this is true all-time
staleness; for shorter windows it's staleness within that window.)
"""
from __future__ import annotations

from ..base import Slide, register, num, commafy, pretty_date

SQL = """
SELECT
  l.track_name, l.artist,
  MAX(s.date)                   AS last_played,
  DATEDIFF(:end_date, MAX(s.date)) AS days_ago,
  COUNT(*)                      AS plays
FROM spotify_dash.spotify.library_tracks l
JOIN spotify_dash.spotify.streaming_history_clean s
  ON l.spotify_track_uri = s.spotify_track_uri
WHERE s.date BETWEEN :start_date AND :end_date
  AND s.engagement_tier IN ('partial', 'full')   -- a play counts only if listened >30s
GROUP BY l.track_name, l.artist, l.spotify_track_uri
ORDER BY last_played ASC, plays DESC, l.track_name ASC
LIMIT 10
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = [{
        "rank": i,
        "title": r.get("track_name"),
        "subtitle": r.get("artist"),
        "metric": commafy(r.get("days_ago")),
        "metric_unit": "days ago",
        "footnote": f"last played {pretty_date(r.get('last_played'))}",
    } for i, r in enumerate(rows, start=1)]
    top = rows[0]["track_name"] if rows else None
    return {
        "items": items,
        "headline": "Gathering dust" if rows else "No liked songs played in this window",
        "recap": {"label": "Dustiest like", "value": top} if top else None,
    }


register(Slide(
    id="gathering_dust",
    kind="top_list",
    category="library_cleanup",
    title="Songs from the stone age",
    subtitle="Liked songs you haven't come back to in ages",
    order=40,
    queries={"main": SQL},
    transform=transform,
))
