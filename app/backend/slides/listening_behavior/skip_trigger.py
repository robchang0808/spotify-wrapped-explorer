"""Listening Behavior - Skip Trigger.

When you DO skip a song (end_reason_clean='skipped_fwd'), how long do you give it
first? Median seconds before skipping (robust to outliers), plus the share of skips
that come within the first 5s / 30s.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy

SQL = """
SELECT
  percentile(ms_played, 0.5)                                          AS median_ms,
  ROUND(100.0 * AVG(CASE WHEN ms_played < 5000  THEN 1.0 ELSE 0 END), 0) AS pct_under_5s,
  ROUND(100.0 * AVG(CASE WHEN ms_played < 30000 THEN 1.0 ELSE 0 END), 0) AS pct_under_30s,
  COUNT(*)                                                            AS total_skips
FROM spotify_dash.spotify.streaming_history_clean
WHERE date BETWEEN :start_date AND :end_date
  AND end_reason_clean = 'skipped_fwd'
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')   -- behavioral: drop 0ms 'ghost' plays
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    skips = int(num(r.get("total_skips")))
    if not skips:
        return {"hero": {"label": "When you skip, you bail after", "value": 0, "unit": "seconds"},
                "recap": {"label": "Skip patience", "value": "—"}}
    median_s = int(round(num(r.get("median_ms")) / 1000.0))
    u5 = int(num(r.get("pct_under_5s")))
    u30 = int(num(r.get("pct_under_30s")))
    return {
        "hero": {"label": "When you skip, you bail after", "value": median_s, "unit": "seconds"},
        "stats": [
            {"label": "of skips within 5s", "value": f"{u5}%"},
            {"label": "within 30s", "value": f"{u30}%"},
            {"label": "songs skipped", "value": commafy(skips)},
        ],
        "recap": {"label": "Skips after", "value": f"{median_s}s"},
    }


register(Slide(
    id="skip_trigger",
    kind="stat",
    category="listening_behavior",
    title="Skipping addiction?",
    subtitle="How long a song gets before you move on",
    order=40,
    queries={"main": SQL},
    transform=transform,
))
