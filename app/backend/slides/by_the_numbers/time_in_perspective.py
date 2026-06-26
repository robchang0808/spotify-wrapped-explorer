"""By The Numbers - Listening Time, In Perspective.

Reframes total listening time as "you could have played your #1 song N times
back to back." The reference is the listener's TOP song in the window (most-played,
matching the Top Tracks ranking). The song's length is estimated as the MEDIAN
ms_played among its *completed* plays — a completed play runs the full track, and
the median is robust to the occasional inflated/garbage ms_played value (MAX is
not; it once reported a 3.4-min song as 7 min). Falls back to MAX if the song was
never completed.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy

SQL = """
WITH totals AS (
  SELECT SUM(ms_played) AS total_ms
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
),
top_song AS (
  -- Same grouping + tiebreak as Top Tracks so the #1 here is guaranteed to be
  -- the same song shown on the Top Tracks slide.
  SELECT
    track_name, artist_name,
    COUNT(*)        AS play_count,
    SUM(ms_played)  AS track_total_ms,
    COALESCE(
      percentile(CASE WHEN end_reason_clean = 'completed' THEN ms_played END, 0.5),
      MAX(ms_played)
    ) AS song_len_ms
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')   -- #1-song ranking: count a play only if >30s (matches Top Tracks)
    AND track_name IS NOT NULL
  GROUP BY track_name, artist_name, album_name, spotify_track_uri
  ORDER BY play_count DESC, track_total_ms DESC, track_name ASC
  LIMIT 1
)
SELECT t.total_ms, s.track_name, s.artist_name, s.song_len_ms, s.play_count
FROM totals t CROSS JOIN top_song s
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    total_ms = num(r.get("total_ms"))
    song_len = num(r.get("song_len_ms"))
    if not r or not song_len:
        return {"hero": {"label": "Listening time, in perspective", "value": 0, "unit": "times"},
                "recap": {"label": "#1 song, on repeat", "value": "0×"}}
    times = int(round(total_ms / song_len))
    track = r.get("track_name")
    return {
        "hero": {"label": "You could have replayed your #1 song",
                 "value": times, "unit": "times back to back"},
        "footnote": f"“{track}” by {r.get('artist_name')}",
        "recap": {"label": "#1 song, on repeat", "value": f"{commafy(times)}×"},
    }


register(Slide(
    id="time_in_perspective",
    kind="stat",
    category="by_the_numbers",
    title="Put another way",
    subtitle="All that time, measured in your favorite song",
    order=70,
    queries={"main": SQL},
    transform=transform,
))
