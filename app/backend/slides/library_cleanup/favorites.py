"""Library Cleanup - Favorites.

Your liked songs, ranked by how much you played them IN THE WINDOW (top 10).

Consolidate by (track_name, artist) identity, NOT spotify_track_uri: the same song
exists under several URIs (single vs album) and library_tracks holds only the one you
liked, so a uri-exact join would drop plays streamed under another uri and undercount
the save. DISTINCT collapses duplicate library rows. HAVING > 0 keeps never-played
likes out of a "songs you actually play the most" list (so a sparse window can't crown
a 0-play save as your #1 favorite).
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
HAVING COUNT(s.spotify_track_uri) > 0
ORDER BY plays DESC, l.track_name ASC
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
    top = rows[0]["track_name"] if rows else None
    return {
        "items": items,
        "headline": "Your favorite liked songs" if rows else "No liked songs played in this window",
        "recap": {"label": "Top liked song", "value": top} if top else None,
    }


register(Slide(
    id="favorites",
    kind="top_list",
    category="library_cleanup",
    title="Not liked, loved.",
    subtitle="The liked songs you actually play the most",
    order=10,
    queries={"main": SQL},
    transform=transform,
))
