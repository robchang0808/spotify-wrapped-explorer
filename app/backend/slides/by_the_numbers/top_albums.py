"""By The Numbers - Top Albums (ranked by play count). Uses the shared ``top_list`` kind."""
from __future__ import annotations

from ..base import Slide, register, commafy, num

SQL = """
SELECT
  album_name, artist_name,
  COUNT(*)                            AS play_count,
  ROUND(SUM(ms_played) / 60000.0, 0)  AS total_minutes
FROM spotify_dash.spotify.streaming_history_clean
WHERE date BETWEEN :start_date AND :end_date AND album_name IS NOT NULL
  AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
GROUP BY album_name, artist_name
ORDER BY play_count DESC, total_minutes DESC, album_name ASC
LIMIT 5
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    items = []
    for i, r in enumerate(rows, start=1):
        items.append({
            "rank": i,
            "title": r.get("album_name"),
            "subtitle": r.get("artist_name"),
            "metric": commafy(r.get("play_count")),
            "metric_unit": "plays",
            "footnote": f"{commafy(int(round(num(r.get('total_minutes')))))} min",
        })
    top = rows[0] if rows else None
    return {
        "items": items,
        "headline": (f"Most-played album: \"{top['album_name']}\"" if top
                     else "No albums in this window"),
        "recap": {"label": "Top album", "value": top["album_name"]} if top else None,
    }


register(Slide(
    id="top_albums",
    kind="top_list",
    category="by_the_numbers",
    title="Your top albums",
    subtitle="The records you lived in",
    order=40,
    queries={"main": SQL},
    transform=transform,
))
