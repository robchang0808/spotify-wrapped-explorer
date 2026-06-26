"""Listening Behavior - How You Listen.

Mirrors the Dashboard notebook's "How You Listen" cell: shuffle vs intentional,
completion vs skip, offline share, and a preformatted average listen length.
Sourced from streams_enriched to match the notebook.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num

SQL = """
SELECT
  ROUND(100.0 * SUM(CASE WHEN shuffle = true  THEN 1 ELSE 0 END) / COUNT(*), 1) AS shuffle,
  ROUND(100.0 * SUM(CASE WHEN shuffle = false THEN 1 ELSE 0 END) / COUNT(*), 1) AS intentional,
  ROUND(100.0 * SUM(CASE WHEN end_reason_clean = 'skipped_fwd' THEN 1 ELSE 0 END) / COUNT(*), 1) AS skip_rate,
  ROUND(100.0 * SUM(CASE WHEN end_reason_clean = 'completed'   THEN 1 ELSE 0 END) / COUNT(*), 1) AS completion_rate,
  ROUND(100.0 * SUM(CASE WHEN offline = true        THEN 1 ELSE 0 END) / COUNT(*), 1) AS offline_listen,
  CONCAT(
    CAST(FLOOR(AVG(ms_played) / 60000) AS STRING), 'm ',
    CAST(FLOOR(MOD(AVG(ms_played) / 1000, 60)) AS STRING), 's'
  ) AS avg_time_listened
FROM spotify_dash.spotify.streams_enriched
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    shuffle = num(r.get("shuffle"))
    avg = r.get("avg_time_listened")
    return {
        "bars": [
            {"label": "Shuffle", "pct": shuffle},
            {"label": "Intentional", "pct": num(r.get("intentional"))},
            {"label": "Songs played to the end", "pct": num(r.get("completion_rate"))},
            {"label": "Skipped forward", "pct": num(r.get("skip_rate"))},
            {"label": "Offline listening", "pct": num(r.get("offline_listen"))},
        ],
        "caption": f"{avg} average listen" if avg else None,
        "headline": "You're a shuffler" if shuffle >= 50 else "You're a curator",
        "recap": {"label": "Shuffle", "value": f"{shuffle}%"},
    }


register(Slide(
    id="how_you_listen",
    kind="bars",
    category="listening_behavior",
    title="How you listen",
    subtitle="Your listening habits, decoded",
    order=10,
    queries={"main": SQL},
    transform=transform,
))
