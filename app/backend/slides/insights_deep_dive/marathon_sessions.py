"""Insights Deep Dive - Marathon Sessions.

Reconstructs continuous listening SESSIONS (runs of plays with <30-min gaps) via
the gap-and-island pattern, and crowns your single longest binge: how many tracks
played back-to-back, its duration, and the local date — plus total sessions, your
typical session length, and that binge's #1 artist.

Pure behavioral: reads streaming_history_clean (no enrichment), so it always
renders. Window functions can't nest inside aggregates, so the LAG/running-sum is
computed in subqueries and the session is aggregated in the outer query.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy, pretty_date, LOCAL_TZ

# A new session starts when the gap from the previous play exceeds 30 minutes
# (1800s). Session duration = last play's END (start + ms_played) minus the first
# play's start, so the closing track's length counts.
SQL = f"""
WITH plays AS (
  SELECT ts, COALESCE(ms_played, 0) AS ms, track_name, artist_name
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND content_type = 'track'
    AND engagement_tier IN ('partial', 'full')   -- a play counts only if >30s (consistent ranking convention)
    AND ts IS NOT NULL
),
flagged AS (
  SELECT ts, ms, track_name, artist_name,
         CASE WHEN LAG(ts) OVER (ORDER BY ts) IS NULL
                   OR UNIX_TIMESTAMP(ts) - UNIX_TIMESTAMP(LAG(ts) OVER (ORDER BY ts)) > 1800
              THEN 1 ELSE 0 END AS new_session
  FROM plays
),
sessioned AS (
  SELECT ts, ms, track_name, artist_name,
         SUM(new_session) OVER (ORDER BY ts ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS session_id
  FROM flagged
),
sess AS (
  SELECT session_id,
         COUNT(*) AS tracks,
         MIN(ts) AS start_ts,
         MIN(UNIX_TIMESTAMP(ts)) AS start_unix,
         MAX(UNIX_TIMESTAMP(ts) + ms / 1000) AS end_unix
  FROM sessioned
  GROUP BY session_id
),
ranked AS (
  SELECT *, (end_unix - start_unix) AS dur_sec,
         ROW_NUMBER() OVER (ORDER BY (end_unix - start_unix) DESC, tracks DESC) AS rn
  FROM sess
),
winner AS (SELECT * FROM ranked WHERE rn = 1),
winner_artist AS (
  SELECT s.artist_name, COUNT(*) AS c
  FROM sessioned s JOIN winner w ON s.session_id = w.session_id
  WHERE s.artist_name IS NOT NULL
  GROUP BY s.artist_name
  ORDER BY c DESC, s.artist_name ASC
  LIMIT 1
)
SELECT
  w.tracks,
  DATE(from_utc_timestamp(w.start_ts, '{LOCAL_TZ}')) AS local_date,
  ROUND(w.dur_sec / 60.0, 0) AS minutes,
  (SELECT artist_name FROM winner_artist) AS top_artist,
  (SELECT COUNT(*) FROM sess) AS total_sessions,
  (SELECT ROUND(PERCENTILE(end_unix - start_unix, 0.5) / 60.0, 0) FROM sess) AS median_min
FROM winner w
"""


def _dur(minutes: int) -> str:
    h, m = divmod(int(minutes), 60)
    return f"{h}h {m}m" if h else f"{m}m"


def transform(results: dict[str, list[dict]]) -> dict | None:
    r = first_row(results["main"])
    tracks = int(num(r.get("tracks")))
    if not tracks:
        return None  # no plays in this window -> hide
    dur_str = _dur(num(r.get("minutes")))
    date = pretty_date(str(r.get("local_date"))) if r.get("local_date") else None
    top_artist = r.get("top_artist") or "—"
    stats = [
        {"label": "listening sessions", "value": commafy(r.get("total_sessions"))},
        {"label": "typical session", "value": f"{int(num(r.get('median_min')))} min"},
        {"label": "longest binge's #1 artist", "value": top_artist},
    ]
    return {
        "hero": {
            "label": "Songs back-to-back in your longest binge",
            "value": tracks,
            "unit": f"{dur_str} nonstop" + (f" · {date}" if date else ""),
        },
        "stats": stats,
        "recap": {"label": "Longest binge", "value": f"{dur_str} · {tracks} songs"},
    }


register(Slide(
    id="marathon_sessions",
    kind="stat",
    category="insights_deep_dive",
    title="Marathon sessions",
    subtitle="Your longest unbroken listening binges",
    order=70,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
))
