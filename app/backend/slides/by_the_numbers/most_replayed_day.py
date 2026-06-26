"""By The Numbers - Most Replayed in a Single Day.

The biggest same-song / same-day replay count: "you played one song N times in a
day". Days are LOCAL calendar days (base.LOCAL_TZ) so "in one day" matches the
listener's real days, not UTC.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, pretty_date, LOCAL_TZ

_LOCAL_DATE = f"DATE(from_utc_timestamp(ts, '{LOCAL_TZ}'))"

SQL = f"""
SELECT track_name, artist_name, play_date, plays
FROM (
  -- Consolidate by (track,artist), NOT uri: a song's same-day plays split across its
  -- single vs album URIs must sum into one daily total, else the hero undercounts.
  SELECT
    track_name, artist_name,
    {_LOCAL_DATE} AS play_date,
    COUNT(*) AS plays
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
    AND track_name IS NOT NULL
  GROUP BY track_name, artist_name, {_LOCAL_DATE}
)
ORDER BY plays DESC, play_date ASC
LIMIT 1
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    if not r:
        return {"hero": {"label": "Most plays of one song in a day", "value": 0, "unit": "plays"},
                "recap": {"label": "Most replays in a day", "value": "0×"}}
    plays = num(r.get("plays"))
    track = r.get("track_name")
    when = pretty_date(r.get("play_date"))
    return {
        "hero": {"label": "You played one song", "value": plays, "unit": "times in a single day"},
        "footnote": f"“{track}” by {r.get('artist_name')} · {when}",
        "recap": {"label": "Most replays in a day", "value": f"{plays}×"},
    }


register(Slide(
    id="most_replayed_day",
    kind="stat",
    category="by_the_numbers",
    title="On heavy rotation",
    subtitle="Your biggest single-day obsession",
    order=50,
    queries={"main": SQL},
    transform=transform,
))
