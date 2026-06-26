"""Insights Deep Dive - The 1% Rule.

How concentrated your listening is: what share of your plays come from your top 1%
of songs. A single headline figure, computed from a compact per-track play-count
histogram (no enrichment needed).
"""
from __future__ import annotations

import math

from ..base import Slide, register, num

# Histogram: how many SONGS have exactly N plays (compact: ~tens of rows).
# Consolidate by (track_name, artist_name) NOT spotify_track_uri — the same song
# appears under multiple URIs (single vs album), which would otherwise fragment a
# song into several "tracks" and split its plays, corrupting the concentration math.
SQL = """
SELECT plays, COUNT(*) AS n_tracks
FROM (
  SELECT COUNT(*) AS plays
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
    AND content_type = 'track'
    AND track_name IS NOT NULL AND artist_name IS NOT NULL
  GROUP BY track_name, artist_name
)
GROUP BY plays
ORDER BY plays DESC
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    hist = [(int(num(r.get("plays"))), int(num(r.get("n_tracks")))) for r in results["main"]]
    total_tracks = sum(n for _, n in hist)
    total_plays = sum(p * n for p, n in hist)
    if total_tracks == 0:
        return None

    top1_count = max(1, math.ceil(total_tracks * 0.01))
    # Walk highest-play tracks first (hist is sorted desc by plays) to sum the plays
    # held by the top 1% of songs.
    taken = 0
    top1_plays = 0
    for plays, n in hist:
        for _ in range(n):
            taken += 1
            if taken <= top1_count:
                top1_plays += plays
            if taken >= top1_count:
                break
        if taken >= top1_count:
            break

    pct1 = round(100.0 * top1_plays / total_plays, 0)
    return {
        "hero": {"label": "The percentage of plays that come from your top 1% of songs",
                 "value": int(pct1), "suffix": "%"},
        "recap": {"label": "Top 1% share", "value": f"{int(pct1)}%"},
    }


register(Slide(
    id="one_percent_rule",
    kind="stat",
    category="insights_deep_dive",
    title="The 1% rule",
    subtitle="How concentrated your listening really is",
    order=60,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
))
