"""Library Cleanup - Artists You Love But Barely Saved.

Artists you play heavily in the window but have saved few (or zero) songs from.
Ranked by an "undersaved" score = plays / (liked songs + 1), so high plays + few
likes float to the top. Only artists with >= 30 plays in the window qualify.

NOTE: library_tracks uses the column `artist` (not `artist_name`); we join it to
the stream's `artist_name`.
"""
from __future__ import annotations

from ..base import Slide, register, num, commafy

SQL = """
WITH plays AS (
  SELECT artist_name, COUNT(*) AS plays
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
    AND artist_name IS NOT NULL
  GROUP BY artist_name
),
likes AS (
  -- Normalize the join key (case/whitespace) so casing differences between
  -- library.artist and streams.artist_name don't wrongly count a liked artist as 0.
  SELECT LOWER(TRIM(artist)) AS artist_key, COUNT(*) AS liked_songs
  FROM spotify_dash.spotify.library_tracks
  GROUP BY LOWER(TRIM(artist))
)
SELECT p.artist_name, p.plays, COALESCE(k.liked_songs, 0) AS liked_songs
FROM plays p
LEFT JOIN likes k ON LOWER(TRIM(p.artist_name)) = k.artist_key
WHERE p.plays >= 30
ORDER BY (p.plays / (COALESCE(k.liked_songs, 0) + 1)) DESC, p.plays DESC, p.artist_name ASC
LIMIT 10
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    if not rows:
        return {"items": [], "headline": "Not enough plays to tell yet"}
    items = []
    for i, r in enumerate(rows, start=1):
        liked = int(num(r.get("liked_songs")))
        items.append({
            "rank": i,
            "title": r.get("artist_name"),
            "subtitle": ("none of their songs are liked" if liked == 0
                         else f"{liked} of their song{'s' if liked != 1 else ''} liked"),
            "metric": commafy(r.get("plays")),
            "metric_unit": "plays",
        })
    return {
        "items": items,
        "headline": "You love them, but barely saved them",
        "recap": {"label": "Undersaved artist", "value": rows[0]["artist_name"]},
    }


register(Slide(
    id="artists_barely_saved",
    kind="top_list",
    category="library_cleanup",
    title="Love them, didn't save them",
    subtitle="Artists you play a ton but rarely add to your library",
    order=60,
    queries={"main": SQL},
    transform=transform,
))
