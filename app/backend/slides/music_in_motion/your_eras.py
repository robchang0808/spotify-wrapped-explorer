"""Music in Motion - Your Eras.

The three biggest "eras" of the trailing year: stretches of consecutive months
dominated by the same #1 artist. We fetch each month's #1 artist, then collapse
consecutive same-artist months into runs (in Python), and surface the top 3 runs
by total plays.
"""
from __future__ import annotations

from ..base import Slide, register, num, commafy, pretty_month

# Each month's #1 artist (by play count) + that artist's plays that month.
SQL = """
WITH monthly AS (
  SELECT DATE_TRUNC('MONTH', date) AS month, artist_name,
         COUNT(*) AS plays
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
    AND artist_name IS NOT NULL
  GROUP BY DATE_TRUNC('MONTH', date), artist_name
),
ranked AS (
  SELECT month, artist_name, plays,
    ROW_NUMBER() OVER (PARTITION BY month ORDER BY plays DESC, artist_name ASC) AS rn
  FROM monthly
)
SELECT month, artist_name, plays
FROM ranked WHERE rn = 1
ORDER BY month
"""


def _era_label(start_month: str, end_month: str) -> str:
    start = pretty_month(start_month)
    end = pretty_month(end_month)
    return start if start == end else f"{start} – {end}"


def _month_index(m) -> int:
    """Absolute month number (year*12+month) from a date/datetime or 'YYYY-MM-...' value."""
    s = str(m)
    return int(s[:4]) * 12 + int(s[5:7])


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    # Collapse consecutive months with the same #1 artist into runs — but only when
    # they are adjacent IN CALENDAR TIME. A month with no qualifying play emits no row,
    # so without the successor check two same-artist months bridged by a silent gap
    # month would merge into one "era" that never actually happened.
    runs = []
    for r in rows:
        artist = r.get("artist_name")
        plays = num(r.get("plays"))
        month = r.get("month")
        if (runs and runs[-1]["artist"] == artist
                and _month_index(month) == _month_index(runs[-1]["end"]) + 1):
            runs[-1]["end"] = month
            runs[-1]["months"] += 1
            runs[-1]["plays"] += plays
        else:
            runs.append({"artist": artist, "start": month, "end": month, "months": 1, "plays": plays})

    # The 3 biggest eras by play count, shown in dominance order (#1 = biggest).
    top = sorted(runs, key=lambda x: x["plays"], reverse=True)[:3]

    items = []
    for i, run in enumerate(top, start=1):
        items.append({
            "rank": i,
            "title": run["artist"],
            "subtitle": _era_label(run["start"], run["end"]),
            "metric": commafy(run["plays"]),
            "metric_unit": "plays",
        })
    return {
        "items": items,
        "headline": "Your eras" if items else "Not enough history for eras",
        "recap": {"label": "Biggest era", "value": top[0]["artist"]} if top else None,
    }


register(Slide(
    id="your_eras",
    kind="top_list",
    category="music_in_motion",
    title="Your eras",
    subtitle="The artists who defined a stretch of your year",
    order=40,
    queries={"main": SQL},
    transform=transform,
))
