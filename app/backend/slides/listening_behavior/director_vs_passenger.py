"""Listening Behavior - Director vs Passenger.

How songs START playing: did you pick them, skip to them, or let autoplay/queue
serve them? Buckets `start_reason_clean`:
  - chose it   = manual_select, play_button            (you picked the track)
  - skipped to = user_skip_fwd, user_skip_back          (you pressed next/prev)
  - autoplay   = autoplay, app_resume, remote_device    (the app served it)
  - other      = the remainder (unknown / errors)       (kept honest, not folded into autoplay)
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num

SQL = """
SELECT
  COUNT(*) AS total,
  SUM(CASE WHEN start_reason_clean IN ('manual_select', 'play_button')            THEN 1 ELSE 0 END) AS chose,
  SUM(CASE WHEN start_reason_clean IN ('user_skip_fwd', 'user_skip_back')          THEN 1 ELSE 0 END) AS navigated,
  SUM(CASE WHEN start_reason_clean IN ('autoplay', 'app_resume', 'remote_device')  THEN 1 ELSE 0 END) AS autoplay
FROM spotify_dash.spotify.streaming_history_clean
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    total = num(r.get("total")) or 1
    pct_chose = round(100.0 * num(r.get("chose")) / total, 1)
    pct_nav = round(100.0 * num(r.get("navigated")) / total, 1)
    pct_auto = round(100.0 * num(r.get("autoplay")) / total, 1)
    pct_other = round(max(0.0, 100.0 - pct_chose - pct_nav - pct_auto), 1)

    if pct_auto >= max(pct_chose, pct_nav):
        headline = "Mostly along for the ride"
    elif pct_chose >= pct_nav:
        headline = "You're in the driver's seat"
    else:
        headline = "You steer by skipping"

    bars = [
        {"label": "Picked it yourself", "pct": pct_chose},
        {"label": "Skipped to it", "pct": pct_nav},
        {"label": "Autoplay", "pct": pct_auto},
    ]
    if pct_other >= 0.5:
        bars.append({"label": "Other", "pct": pct_other})

    return {
        "headline": headline,
        "bars": bars,
        "caption": f"{pct_chose}% chosen · {pct_auto}% autoplay",
        "recap": {"label": "Intentionally picked", "value": f"{pct_chose}%"},
    }


register(Slide(
    id="director_vs_passenger",
    kind="bars",
    category="listening_behavior",
    title="Director or passenger",
    subtitle="Who decides what plays — you or the algorithm",
    order=30,
    queries={"main": SQL},
    transform=transform,
))
