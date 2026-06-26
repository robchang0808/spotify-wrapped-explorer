"""Library Cleanup - Playlist Perfection.

A snapshot of your playlists (not windowed): how many you keep, total songs across
them, your biggest and smallest, and the one that's gone longest without a new
track ("quietest"). Staleness is measured to the window's end date.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy, pretty_date

SQL = """
WITH pl AS (
  SELECT playlist_name, COUNT(*) AS tracks, MAX(added_date) AS last_add
  FROM spotify_dash.spotify.playlist_tracks
  GROUP BY playlist_name
)
SELECT
  (SELECT COUNT(*) FROM pl) AS playlist_count,
  -- Unique SONGS, consolidated by (track,artist) identity so a track present as both
  -- single and album release counts once (a per-song concentration metric, not a uri count).
  (SELECT COUNT(DISTINCT lower(track_name) || '|' || lower(artist_name))
     FROM spotify_dash.spotify.playlist_tracks WHERE track_name IS NOT NULL) AS total_tracks,
  b.playlist_name  AS biggest_name,  b.tracks   AS biggest_tracks,
  s.playlist_name  AS smallest_name, s.tracks   AS smallest_tracks,
  st.playlist_name AS stalest_name,  st.last_add AS stalest_date,
  DATEDIFF(:end_date, st.last_add) AS stalest_days
FROM      (SELECT playlist_name, tracks   FROM pl ORDER BY tracks DESC,  playlist_name ASC LIMIT 1) b
CROSS JOIN (SELECT playlist_name, tracks   FROM pl ORDER BY tracks ASC,   playlist_name ASC LIMIT 1) s
-- NULLS LAST: a playlist whose tracks all have an unknown added_date must not sort
-- ahead of genuinely-dated playlists and be mislabeled the "quietest".
CROSS JOIN (SELECT playlist_name, last_add FROM pl ORDER BY last_add ASC NULLS LAST, playlist_name ASC LIMIT 1) st
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    if not r or not num(r.get("playlist_count")):
        return {"headers": [{"value": 0, "label": "playlists"}], "rows": [],
                "recap": {"label": "Playlists", "value": "0"}}
    pc = int(num(r.get("playlist_count")))
    total = int(num(r.get("total_tracks")))
    return {
        # Two headline counts, shown side by side in the same format.
        "headers": [
            {"value": pc, "label": "playlists"},
            {"value": total, "label": "unique songs"},
        ],
        # Three detail rows: "<label>: <playlist name>" (left), value + unit (right).
        "rows": [
            {"left": "Biggest", "name": r.get("biggest_name"),
             "value": commafy(r.get("biggest_tracks")), "unit": "songs"},
            {"left": "Smallest", "name": r.get("smallest_name"),
             "value": commafy(r.get("smallest_tracks")), "unit": "songs"},
            {"left": "Quietest", "name": r.get("stalest_name"),
             "value": pretty_date(r.get("stalest_date")), "unit": "last updated"},
        ],
        "recap": {"label": "Playlists", "value": str(pc)},
    }


register(Slide(
    id="playlist_perfection",
    kind="playlist_perfection",
    category="library_cleanup",
    title="Playlist perfection",
    subtitle="Your playlists at a glance",
    order=70,
    queries={"main": SQL},
    transform=transform,
))
