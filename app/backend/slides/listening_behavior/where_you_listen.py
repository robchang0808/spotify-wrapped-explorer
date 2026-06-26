"""Listening Behavior - Where You Listen.

The device mix behind your plays (iPhone / Mac / Android / Windows / Other).
"""
from __future__ import annotations

from ..base import Slide, register, num

# Fold the raw device enum into clean buckets in SQL so NULL/''/Unknown/Other all
# merge into one row (no duplicate or split bars), and order deterministically.
SQL = """
SELECT device_bucket AS device, COUNT(*) AS plays
FROM (
  SELECT CASE WHEN device IS NULL OR device IN ('', 'Unknown', 'Other')
              THEN 'Other / unknown' ELSE device END AS device_bucket
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
)
GROUP BY device_bucket
ORDER BY plays DESC, device ASC
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    total = sum(num(r.get("plays")) for r in rows) or 1
    bars = [{"label": r.get("device"), "pct": round(100.0 * num(r.get("plays")) / total, 1)}
            for r in rows]
    top = rows[0].get("device") if rows else None
    return {
        "headline": f"You listen mostly on {top}" if top else "Where you listen",
        "bars": bars,
        "recap": {"label": "Main device", "value": top} if top else None,
    }


register(Slide(
    id="where_you_listen",
    kind="bars",
    category="listening_behavior",
    title="Where you listen",
    subtitle="The devices behind your plays",
    order=60,
    queries={"main": SQL},
    transform=transform,
))
