"""Library Cleanup - Forgotten Favorites.

Your liked songs ranked by FEWEST plays in the window (bottom 10) - the saves
you've barely touched. LEFT JOIN keeps zero-play likes, so never-played likes
surface here as 0.

Consolidate by (track_name, artist) identity, NOT spotify_track_uri: because the
list headlines the LOWEST count, uri fragmentation is the opposite of cosmetic — a
heavily-played save whose plays land under a different uri than the one liked would
join ~0 and be falsely crowned the #1 "most neglected like". DISTINCT collapses
duplicate library rows.
"""
from __future__ import annotations

from ..base import Slide, register, commafy

SQL = """
SELECT l.track_name, l.artist, COUNT(s.spotify_track_uri) AS plays
FROM (SELECT DISTINCT track_name, artist FROM spotify_dash.spotify.library_tracks) l
LEFT JOIN spotify_dash.spotify.streaming_history_clean s
  ON s.track_name = l.track_name AND s.artist_name = l.artist
  AND s.date BETWEEN :start_date AND :end_date
  AND s.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
GROUP BY l.track_name, l.artist
ORDER BY plays ASC, l.track_name ASC
LIMIT 10
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = [{
        "rank": i,
        "title": r.get("track_name"),
        "subtitle": r.get("artist"),
        "metric": commafy(r.get("plays")),
        "metric_unit": "plays",
    } for i, r in enumerate(rows, start=1)]
    bottom = rows[0]["track_name"] if rows else None
    return {
        "items": items,
        "headline": "Liked, but barely played" if rows else "No liked songs to show",
        "recap": {"label": "Most neglected like", "value": bottom} if bottom else None,
    }


register(Slide(
    id="forgotten_favorites",
    kind="top_list",
    category="library_cleanup",
    title="Forgotten favorites",
    subtitle="Saved songs gathering dust in your library",
    order=20,
    queries={"main": SQL},
    transform=transform,
))
