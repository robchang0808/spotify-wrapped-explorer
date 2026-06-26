"""Music in Motion - Your Year in Motion.

Hours listened per month across the trailing year, as a line chart, with the peak
month highlighted. Uses the `trend` renderer.
"""
from __future__ import annotations

from ..base import Slide, register, num, pretty_month

SQL = """
WITH spine AS (
  -- Every calendar month the WINDOW spans, so a silent month shows as 0 (not skipped)
  -- and the "average per month" divides by the true span, not just active months.
  SELECT explode(sequence(
           DATE_TRUNC('MONTH', DATE(:start_date)),
           DATE_TRUNC('MONTH', DATE(:end_date)),
           INTERVAL 1 MONTH)) AS month
),
agg AS (
  SELECT DATE_TRUNC('MONTH', date) AS month,
         ROUND(SUM(ms_played) / 3600000.0, 1) AS hours
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  GROUP BY DATE_TRUNC('MONTH', date)
)
SELECT s.month AS month, COALESCE(a.hours, 0.0) AS hours
FROM spine s
LEFT JOIN agg a ON s.month = a.month
ORDER BY s.month
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    points = [{"label": pretty_month(r.get("month")),  # "Nov 2025"
               "value": num(r.get("hours"))} for r in rows]
    if not points:
        return {"points": [], "headline": "Your year in motion"}
    n = len(points)
    # Five x-axis ticks: start + each quarter, evenly spaced so they line up with
    # the chart's space-between axis labels. (dedup collapses ticks for tiny ranges.)
    tick_idx = sorted({round(q * (n - 1)) for q in (0, 0.25, 0.5, 0.75, 1)})
    x_ticks = [points[i]["label"] for i in tick_idx]
    avg = round(sum(p["value"] for p in points) / n, 1)
    peak = max(points, key=lambda p: p["value"])  # for the outro recap only
    return {
        "points": points,
        "x_ticks": x_ticks,           # custom 5-point x-axis (no peak dot)
        "unit": "hours",
        "headline": "Your year in motion",
        "footnote": f"Average Hours per Month: {avg}",
        "recap": {"label": "Biggest month", "value": peak["label"]},
    }


register(Slide(
    id="year_in_motion",
    kind="trend",
    category="music_in_motion",
    title="Your year in motion",
    subtitle="Hours of music, month by month",
    order=10,
    queries={"main": SQL},
    transform=transform,
))
