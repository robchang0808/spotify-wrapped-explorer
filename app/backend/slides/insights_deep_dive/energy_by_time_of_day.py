"""Insights Deep Dive - Energy by Time of Day.

Average track energy across the local hours of the day (audio features x local
time). Hidden until track_audio_features has data.
"""
from __future__ import annotations

from ..base import Slide, register, num, LOCAL_TZ

SQL = f"""
SELECT HOUR(from_utc_timestamp(ts, '{LOCAL_TZ}')) AS h,
       ROUND(AVG(energy) * 100, 1) AS energy_pct,
       COUNT(*) AS n
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND energy IS NOT NULL
GROUP BY HOUR(from_utc_timestamp(ts, '{LOCAL_TZ}'))
ORDER BY h
"""


def _label_hour(h: int) -> str:
    if h == 0:
        return "12 AM"
    if h < 12:
        return f"{h} AM"
    if h == 12:
        return "12 PM"
    return f"{h - 12} PM"


def transform(results: dict[str, list[dict]]) -> dict | None:
    by_hour = {int(r["h"]): (num(r.get("energy_pct")), int(num(r.get("n"))))
               for r in results["main"] if r.get("h") is not None}
    if not by_hour:
        return None  # no audio coverage yet -> hide
    total_n = sum(n for _, n in by_hour.values())
    # Neutral fill for any hour with no plays, so the curve spans a true 0-23 axis
    # without misleading dips to zero. (Real data covers nearly every hour anyway.)
    avg_energy = round(sum(v for v, _ in by_hour.values()) / len(by_hour), 1)
    points = [{"label": _label_hour(h),
               "value": by_hour[h][0] if h in by_hour else avg_energy} for h in range(24)]

    # Robust peak: a handful of late-night plays can post a high AVERAGE energy on
    # tiny volume (the classic "3am looks most energetic" artifact). Only consider
    # hours that carry a meaningful share of plays. Index == hour, so it lines up
    # with the 24-point series above for the chart's peak marker.
    min_n = max(30, 0.02 * total_n)
    eligible = [(h, v) for h, (v, n) in by_hour.items() if n >= min_n] or \
               [(h, v) for h, (v, n) in by_hour.items()]
    peak_h, peak_v = max(eligible, key=lambda t: t[1])
    return {
        "points": points,
        "peak": {"index": peak_h, "label": _label_hour(peak_h), "value": peak_v},
        "unit": "energy",
        "headline": "Your energy through the day",
        # Anchor the x-axis to the full 24-hour clock (5 evenly spaced markers).
        "x_ticks": ["12 AM", "6 AM", "12 PM", "6 PM", "11 PM"],
        "footnote": f"Most energetic around {_label_hour(peak_h)} ({peak_v:.0f}/100 energy)",
        "recap": {"label": "Peak energy", "value": _label_hour(peak_h)},
    }


register(Slide(
    id="energy_by_time_of_day",
    kind="trend",
    category="insights_deep_dive",
    title="Energy by time of day",
    subtitle="When your music hits hardest",
    order=30,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
))
