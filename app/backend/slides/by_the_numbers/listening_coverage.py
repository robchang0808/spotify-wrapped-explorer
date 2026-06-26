"""By The Numbers - Listening Coverage.

What share of the days in the window you actually pressed play on.
"You listened on 724 of 730 days — 99%." Uses the UTC `date` column (the same
column the window is filtered on) so the numerator and the window length agree.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy

SQL = """
SELECT
  COUNT(DISTINCT date)               AS days_listened,
  DATEDIFF(:end_date, :start_date) + 1 AS days_in_window
FROM spotify_dash.spotify.streaming_history_clean
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    listened = int(num(r.get("days_listened")))
    total = int(num(r.get("days_in_window"))) or 1
    pct = round(100.0 * listened / total, 1)
    return {
        "hero": {"label": "You pressed play on", "value": pct, "suffix": "%",
                 "unit": "of the days"},
        "bar": {"pct": pct},
        "footnote": f"{commafy(listened)} of {commafy(total)} days had a listen",
        "recap": {"label": "Days you listened", "value": f"{pct}%"},
    }


register(Slide(
    id="listening_coverage",
    kind="stat",
    category="by_the_numbers",
    title="Days in your life",
    subtitle="How often music was part of your day",
    order=60,
    queries={"main": SQL},
    transform=transform,
))
