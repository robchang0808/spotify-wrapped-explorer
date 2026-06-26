"""Insights Deep Dive - Did You Click?

A search-to-action funnel from your in-app searches (search_queries_clean): the
share of your real searches that ended in a click, plus total searches, the share
that were half-typed throwaways, and your busiest search day.

Reads a separate, fully populated table (no enrichment), so it renders on its own.
NOTE: had_click is a click on a search RESULT, not necessarily a stream — framed as
"click-through", not "played".
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy, pretty_date, LOCAL_TZ

# Drop half-typed fragments (is_partial: query length <= 2) from the click-through
# denominator so a fat-finger that never resolved doesn't count as a "real" search.
SUMMARY_SQL = """
SELECT
  COUNT(*) AS total,
  SUM(CASE WHEN is_partial = false THEN 1 ELSE 0 END)                     AS real_searches,
  SUM(CASE WHEN is_partial = false AND had_click = true THEN 1 ELSE 0 END) AS real_clicks,
  SUM(CASE WHEN is_partial = true THEN 1 ELSE 0 END)                      AS partials
FROM spotify_dash.spotify.search_queries_clean
WHERE CAST(search_time AS DATE) BETWEEN :start_date AND :end_date
"""

BUSIEST_SQL = f"""
SELECT DATE(from_utc_timestamp(search_time, '{LOCAL_TZ}')) AS d, COUNT(*) AS c
FROM spotify_dash.spotify.search_queries_clean
WHERE CAST(search_time AS DATE) BETWEEN :start_date AND :end_date
GROUP BY 1
ORDER BY c DESC, d DESC
LIMIT 1
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    s = first_row(results["summary"])
    total = int(num(s.get("total")))
    if not total:
        return None  # no search data in this window -> hide

    real = int(num(s.get("real_searches")))
    clicks = int(num(s.get("real_clicks")))
    partials = int(num(s.get("partials")))
    ctr = round(100.0 * clicks / real) if real else 0
    partial_pct = round(100.0 * partials / total)

    b = first_row(results["busiest"])
    busiest = pretty_date(str(b.get("d"))) if b and b.get("d") else None

    stats = [
        {"label": "searches", "value": commafy(total)},
        {"label": "led to a click", "value": commafy(clicks)},
        {"label": "half-typed & dropped", "value": f"{partial_pct}%"},
    ]
    if busiest:
        stats.append({"label": "busiest search day", "value": busiest})

    return {
        "hero": {"label": "Searches that ended in a click", "value": int(ctr), "suffix": "%"},
        "stats": stats,
        "recap": {"label": "Search click-through", "value": f"{int(ctr)}%"},
    }


register(Slide(
    id="did_you_click",
    kind="stat",
    category="insights_deep_dive",
    title="Did you click?",
    subtitle="What you searched for, and whether you pressed play",
    order=90,
    queries={"summary": SUMMARY_SQL, "busiest": BUSIEST_SQL},
    transform=transform,
    hide_when_empty=True,
))
