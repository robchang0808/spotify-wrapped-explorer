"""Insights Deep Dive - Ahead of the Curve.

Now-popular songs you were into early. Among tracks that are currently popular
(Spotify popularity >= 60), the ones you started playing earliest in the window.

CAVEAT: Spotify only exposes *current* popularity (no historical), so this is an
honest proxy — "songs that are big now, that you've been playing for a while" —
not a claim about popularity at the time you found them. Hidden until track_metadata
has data.
"""
from __future__ import annotations

from ..base import Slide, register, num, commafy, pretty_date

# Consolidate by (track_name, artist_name), not by URI: the same song lives under
# several spotify_track_uri (single vs album), which would otherwise duplicate list
# rows, split play counts, and make first_play the earliest play of one URI rather
# than of the song. popularity is the MAX across the song's URIs, and the >=60 gate
# moves to HAVING so the full play history of a now-popular song is counted.
SQL = """
SELECT s.track_name, s.artist_name,
       MAX(tm.popularity) AS popularity,
       MIN(s.date)        AS first_play,
       COUNT(*)           AS plays
FROM spotify_dash.spotify.streaming_history_clean s
JOIN spotify_dash.spotify.track_metadata tm ON s.spotify_track_uri = tm.spotify_track_uri
WHERE s.date BETWEEN :start_date AND :end_date
  AND s.engagement_tier IN ('partial', 'full')   -- a play counts only if >30s (consistent ranking definition)
  AND s.track_name IS NOT NULL AND s.artist_name IS NOT NULL
GROUP BY s.track_name, s.artist_name
HAVING MAX(tm.popularity) >= 60 AND COUNT(*) >= 3
ORDER BY first_play ASC, popularity DESC, s.track_name ASC
LIMIT 10
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    rows = results["main"]
    if not rows:
        return None  # enrichment not run yet / nobody qualifies -> hide
    items = [{
        "rank": i,
        "title": r.get("track_name"),
        "subtitle": r.get("artist_name"),
        "metric": f"{int(num(r.get('popularity')))}",
        "metric_unit": "/100 now",
        "footnote": f"playing since {pretty_date(r.get('first_play'))} · {commafy(r.get('plays'))} plays",
    } for i, r in enumerate(rows, start=1)]
    return {
        "items": items,
        "headline": "You were ahead of the curve",
        "caption": "big now — you were into them early (by current popularity)",
        "recap": {"label": "Early call", "value": rows[0]["track_name"]},
    }


register(Slide(
    id="ahead_of_the_curve",
    kind="top_list",
    category="insights_deep_dive",
    title="Ahead of the curve",
    subtitle="Now-popular songs you found first",
    order=120,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
    counts_in_badge=False,  # needs track popularity (0 rows now) — not live yet
))
