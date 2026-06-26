"""Library Cleanup - Should Be Liked.

Songs you play a lot but have NOT saved, top 10 by plays in the window.

Two subtleties handled here (the same recording can exist under multiple
spotify_track_uri values - single vs album release, etc.):
  - Consolidate by (track_name, artist_name), NOT by uri, so a song's plays aren't
    split across its URIs (which would corrupt the ranking / #1).
  - Exclude by IDENTITY (NOT EXISTS on name + artist), not just by exact-URI
    is_saved - otherwise a song liked under one URI but played under another would
    be wrongly recommended as "never saved".
"""
from __future__ import annotations

from ..base import Slide, register, commafy

SQL = """
SELECT s.track_name, s.artist_name, COUNT(*) AS plays
FROM spotify_dash.spotify.streams_enriched s
WHERE s.date BETWEEN :start_date AND :end_date
  AND s.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
  AND s.track_name IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM spotify_dash.spotify.library_tracks l
    WHERE l.track_name = s.track_name AND l.artist = s.artist_name
  )
GROUP BY s.track_name, s.artist_name
ORDER BY plays DESC, s.track_name ASC
LIMIT 10
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = [{
        "rank": i,
        "title": r.get("track_name"),
        "subtitle": r.get("artist_name"),
        "metric": commafy(r.get("plays")),
        "metric_unit": "plays",
    } for i, r in enumerate(rows, start=1)]
    top = rows[0]["track_name"] if rows else None
    return {
        "items": items,
        "headline": "You should probably like these" if rows else "Your library's caught up",
        "recap": {"label": "Top unsaved track", "value": top} if top else None,
    }


register(Slide(
    id="should_be_liked",
    kind="top_list",
    category="library_cleanup",
    title="Should be liked",
    subtitle="Constantly played, never saved",
    order=50,
    queries={"main": SQL},
    transform=transform,
))
