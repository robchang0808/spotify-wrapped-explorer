"""Insights Deep Dive - Mainstream-o-meter.

Average Spotify popularity of what you play (0-100, play-weighted) + your most
beloved deep cut. Hidden until track_metadata popularity has data.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy

AVG_SQL = """
SELECT ROUND(AVG(track_popularity), 0) AS avg_pop, COUNT(*) AS n
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND track_popularity IS NOT NULL
"""

# Your most-played track with the lowest current popularity (a "deep cut").
# Consolidate by (track_name, artist_name), not URI: a song under several URIs
# would otherwise have its plays split, under-counting them and wrongly failing the
# HAVING COUNT(*) >= 5 gate. popularity = MIN across the song's URIs.
DEEP_CUT_SQL = """
SELECT track_name, artist_name, COUNT(*) AS plays, MIN(track_popularity) AS popularity
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND track_popularity IS NOT NULL
  AND track_name IS NOT NULL AND artist_name IS NOT NULL
GROUP BY track_name, artist_name
HAVING COUNT(*) >= 5
ORDER BY popularity ASC, plays DESC, track_name ASC
LIMIT 1
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    a = first_row(results["avg"])
    if not a or not num(a.get("n")):
        return None  # enrichment not run yet -> hide
    avg_pop = int(num(a.get("avg_pop")))
    label = "You're a chart-rider" if avg_pop >= 60 else ("You're a deep-digger" if avg_pop < 40 else "Half mainstream, half hidden")
    out = {
        "hero": {"label": "Mainstream-o-meter", "value": avg_pop, "unit": "/100 average popularity"},
        "bar": {"pct": avg_pop},
        "recap": {"label": "Mainstream", "value": f"{avg_pop}/100"},
    }
    dc = first_row(results["deep_cut"])
    if dc:
        out["footnote"] = (f"{label} · your deepest cut: “{dc.get('track_name')}” — "
                           f"{dc.get('artist_name')} (popularity {int(num(dc.get('popularity')))}, "
                           f"{commafy(dc.get('plays'))} plays)")
    else:
        out["footnote"] = label
    return out


register(Slide(
    id="mainstream_o_meter",
    kind="stat",
    category="insights_deep_dive",
    title="Mainstream-o-meter",
    subtitle="How mainstream is your taste, really?",
    order=130,
    queries={"avg": AVG_SQL, "deep_cut": DEEP_CUT_SQL},
    transform=transform,
    hide_when_empty=True,
    counts_in_badge=False,  # needs track popularity (0 rows now) — not live yet
))
