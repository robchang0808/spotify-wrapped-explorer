"""Listening Behavior - When You Listen.

All time-of-day / day-of-week analysis is done in the listener's LOCAL timezone
(base.LOCAL_TZ). The stored hour/date/day_of_week columns are UTC, which made the
heatmap look shifted (heavy "early morning", empty "afternoon"); converting ts via
from_utc_timestamp fixes that.

Three queries feed one slide:
  - peak_day:     the single biggest listening day (local calendar day)
  - day_of_week:  total + average hours for each weekday (the weekday breakdown)
  - heatmap:      a local hour x weekday grid
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, pretty_date, LOCAL_TZ

# Local wall-clock timestamp, computed once per row in a subquery.
_LOCAL_TS = f"from_utc_timestamp(ts, '{LOCAL_TZ}')"

PEAK_DAY_SQL = f"""
SELECT local_date AS date, COUNT(*) AS total_plays,
  ROUND(SUM(ms_played) / 3600000.0, 1) AS total_hours
FROM (
  SELECT ms_played, DATE({_LOCAL_TS}) AS local_date
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
)
GROUP BY local_date
ORDER BY SUM(ms_played) DESC, local_date ASC   -- raw sum + earliest-date tiebreak (deterministic)
LIMIT 1
"""

DAY_OF_WEEK_SQL = f"""
SELECT
  weekday_num,
  CASE weekday_num
    WHEN 1 THEN 'Sun' WHEN 2 THEN 'Mon' WHEN 3 THEN 'Tue' WHEN 4 THEN 'Wed'
    WHEN 5 THEN 'Thu' WHEN 6 THEN 'Fri' WHEN 7 THEN 'Sat' END AS weekday_name,
  ROUND(SUM(ms_played) / 3600000.0, 2) AS total_hours,
  ROUND(SUM(ms_played) / 3600000.0 / COUNT(DISTINCT local_date), 2) AS avg_hours
FROM (
  SELECT ms_played,
    DAYOFWEEK({_LOCAL_TS}) AS weekday_num,
    DATE({_LOCAL_TS})      AS local_date
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
)
GROUP BY weekday_num
ORDER BY weekday_num
"""

# 7 x 24 grid. dow is 1=Sun..7=Sat, hour is local 0..23.
HEATMAP_SQL = f"""
SELECT dow, hour, ROUND(SUM(ms_played) / 3600000.0, 2) AS hours
FROM (
  SELECT ms_played,
    DAYOFWEEK({_LOCAL_TS}) AS dow,
    HOUR({_LOCAL_TS})      AS hour
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
)
GROUP BY dow, hour
ORDER BY dow, hour
"""

# Display order Mon..Sun (DAYOFWEEK: 1=Sun..7=Sat).
_DISPLAY_ORDER = [2, 3, 4, 5, 6, 7, 1]
_DISPLAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _label_hour(h: int) -> str:
    if h == 0:
        return "12 AM"
    if h < 12:
        return f"{h} AM"
    if h == 12:
        return "12 PM"
    return f"{h - 12} PM"


def transform(results: dict[str, list[dict]]) -> dict:
    peak = first_row(results["peak_day"])
    dow_rows = {int(r["weekday_num"]): r for r in results["day_of_week"]}
    heat_rows = results["heatmap"]

    # Dense 7x24 grid keyed by (dow 1..7, hour 0..23).
    grid = {(d, h): 0.0 for d in range(1, 8) for h in range(24)}
    max_cell = 0.0
    for r in heat_rows:
        d, h = int(r["dow"]), int(r["hour"])
        v = float(num(r.get("hours")))
        grid[(d, h)] = v
        max_cell = max(max_cell, v)

    # Peak hour across the whole window (sum over all weekdays).
    hour_totals = {h: sum(grid[(d, h)] for d in range(1, 8)) for h in range(24)}
    peak_hour = max(hour_totals, key=hour_totals.get) if any(hour_totals.values()) else None

    # Weekday breakdown in Mon..Sun order, with average hours/day.
    weekdays = []
    for dnum, name in zip(_DISPLAY_ORDER, _DISPLAY_NAMES):
        row = dow_rows.get(dnum, {})
        weekdays.append({
            "name": name,
            "avg": num(row.get("avg_hours")),
            "total": num(row.get("total_hours")),
        })
    busiest = max(weekdays, key=lambda w: w["avg"], default=None) if weekdays else None
    max_avg = max((w["avg"] for w in weekdays), default=0)

    matrix = [[round(grid[(d, h)], 2) for h in range(24)] for d in _DISPLAY_ORDER]

    return {
        "peak_day": {
            "date": pretty_date(peak.get("date")) if peak else None,
            "hours": num(peak.get("total_hours")) if peak else 0,
            "plays": num(peak.get("total_plays")) if peak else 0,
        } if peak else None,
        "peak_hour": {"hour": peak_hour, "label": _label_hour(peak_hour)} if peak_hour is not None else None,
        "busiest_weekday": busiest["name"] if busiest else None,
        "weekdays": weekdays,           # [{name, avg, total}] Mon..Sun
        "weekday_max_avg": round(max_avg, 2),
        "heatmap": {
            "day_labels": _DISPLAY_NAMES,
            "hour_labels": [_label_hour(h) for h in range(24)],
            "matrix": matrix,
            "max": round(max_cell, 2),
        },
        "headline": (f"Your prime time is {_label_hour(peak_hour)}"
                     if peak_hour is not None else "When you listen"),
        "recap": ({"label": "Prime time", "value": _label_hour(peak_hour)}
                  if peak_hour is not None else None),
    }


register(Slide(
    id="when_you_listen",
    kind="when_you_listen",
    category="listening_behavior",
    title="When you listen",
    subtitle="Your week, by day and by the hour",
    order=20,
    queries={
        "peak_day": PEAK_DAY_SQL,
        "day_of_week": DAY_OF_WEEK_SQL,
        "heatmap": HEATMAP_SQL,
    },
    transform=transform,
))
