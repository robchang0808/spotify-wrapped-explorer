"""Music in Motion - Listening Anniversary.

An ALL-TIME milestone (deliberately ignores the window): how long you've been
listening, your total streams, and your very first song ever played.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy, pretty_date, LOCAL_TZ

# Displayed milestone dates must be in the listener's local zone (ts is UTC), else a
# play near local midnight renders on the wrong calendar day.
_LOCAL_TS = f"from_utc_timestamp(ts, '{LOCAL_TZ}')"
_LOCAL_DATE = f"DATE({_LOCAL_TS})"

ANNIVERSARY_SQL = f"""
SELECT
  MIN({_LOCAL_DATE}) AS first_date,
  MAX({_LOCAL_DATE}) AS last_date,
  DATEDIFF(MAX({_LOCAL_DATE}), MIN({_LOCAL_DATE})) AS span_days,
  -- streams follow the >30s "counts as a play" convention (partial + full)
  SUM(CASE WHEN engagement_tier IN ('partial', 'full') THEN 1 ELSE 0 END) AS total_streams
FROM spotify_dash.spotify.streaming_history_clean
WHERE engagement_tier IN ('accidental', 'skip', 'partial', 'full')
"""

FIRST_SONG_SQL = f"""
SELECT track_name, artist_name, CAST({_LOCAL_TS} AS DATE) AS played_date
FROM spotify_dash.spotify.streaming_history_clean
WHERE content_type = 'track'
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND track_name IS NOT NULL
ORDER BY ts ASC
LIMIT 1
"""


def transform(results: dict[str, list[dict]]) -> dict:
    a = first_row(results["anniversary"])
    first_date = a.get("first_date")
    years = round(num(a.get("span_days")) / 365.25, 1)

    f = first_row(results["first_song"])
    footnote = None
    if f:
        footnote = (f"Your very first song: “{f.get('track_name')}” by "
                    f"{f.get('artist_name')} on {pretty_date(f.get('played_date'))}")

    return {
        "hero": {"label": "You've been listening for", "value": years, "unit": "years"},
        "stats": [
            {"label": "first listen", "value": pretty_date(first_date) or "—"},
            {"label": "all time streams", "value": commafy(a.get("total_streams"))},
        ],
        "footnote": footnote,
        "recap": {"label": "Listening since", "value": pretty_date(first_date)} if first_date else None,
    }


register(Slide(
    id="listening_anniversary",
    kind="stat",
    category="music_in_motion",
    title="Your listening anniversary",
    subtitle="Where it all began",
    order=70,
    queries={"anniversary": ANNIVERSARY_SQL, "first_song": FIRST_SONG_SQL},
    transform=transform,
))
