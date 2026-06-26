"""Music in Motion - Busiest vs Quietest Month.

The single biggest and smallest listening months across the trailing year.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, pretty_month

SQL = """
WITH m AS (
  SELECT DATE_TRUNC('MONTH', date) AS month,
         ROUND(SUM(ms_played) / 3600000.0, 1) AS hours
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  GROUP BY DATE_TRUNC('MONTH', date)
)
SELECT
  (SELECT month FROM m ORDER BY hours DESC, month ASC LIMIT 1) AS busiest_month,
  (SELECT hours FROM m ORDER BY hours DESC, month ASC LIMIT 1) AS busiest_hours,
  (SELECT month FROM m ORDER BY hours ASC, month ASC LIMIT 1) AS quietest_month,
  (SELECT hours FROM m ORDER BY hours ASC, month ASC LIMIT 1) AS quietest_hours
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    r = first_row(results["main"])
    busiest = pretty_month(r.get("busiest_month"))
    quietest = pretty_month(r.get("quietest_month"))
    # The scalar subqueries always return one row, but it's all-NULL on an empty window
    # or an isolated query failure — hide rather than render "Your biggest month was None".
    if not busiest:
        return None
    return {
        "hero": {"label": f"Your biggest month was {busiest}", "value": num(r.get("busiest_hours")),
                 "unit": "hours of music"},
        "stats": [
            {"label": "quietest month", "value": quietest or "—"},
            {"label": "that month", "value": f"{num(r.get('quietest_hours'))} hrs"},
        ],
        "recap": {"label": "Busiest month", "value": busiest},
    }


register(Slide(
    id="busiest_quietest_month",
    kind="stat",
    category="music_in_motion",
    title="Peaks and valleys",
    subtitle="Your busiest and quietest months",
    order=20,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
))
