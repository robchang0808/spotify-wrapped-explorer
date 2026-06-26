"""Listening Behavior - Listening Personality (the category capstone).

A deterministic, explainable archetype derived from the listener's own metrics.
Every metric that DRIVES the label is also DISPLAYED on the slide, so the verdict
is always justified by a visible number.

Two independent axes pick a base archetype (a 2x2 grid):

  INTENT  - "director" if you set tracks in motion yourself at least as often as
            autoplay carries you: (chose + skipped_to) >= autoplay.
              chose      = start_reason_clean in (manual_select, play_button)
              skipped_to = start_reason_clean in (user_skip_fwd, user_skip_back)
              autoplay   = start_reason_clean in (autoplay, app_resume, remote_device)
            So "passenger" means autoplay is the dominant way songs start — which is
            exactly what the Cruiser/Skimmer taglines say. We display `autoplay %`
            as the justifying trait.

  DEPTH   - "deep" if at least half of plays are FULL listens (full_pct >= 50).
            "Full" = played 80%+ of the song's LENGTH (duration-relative, the same
            convention as the Attention Span slide; song length comes from
            track_metadata.duration_ms or the median of the song's completed plays,
            falling back to the 2 min+ tier when unknown). We display `full %` so the
            shown number is the one the decision used.

  +---------------+------------------+----------------------+
  |               | deep             | restless             |
  +---------------+------------------+----------------------+
  | director      | The Curator      | The Selector         |
  | passenger     | The Cruiser      | The Skimmer          |
  +---------------+------------------+----------------------+

Then two modifiers refine it:
  - TIME prefix from the single peak local listening hour: 22:00-04:59 -> "Night-Owl",
    05:00-08:59 -> "Early-Bird", otherwise no prefix.
  - SHUFFLE note appended to the tagline (>=65% -> "almost always on shuffle";
    <=25% -> "rarely on shuffle").
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, LOCAL_TZ

_LOCAL_HOUR = f"HOUR(from_utc_timestamp(ts, '{LOCAL_TZ}'))"

METRICS_SQL = """
WITH lengths AS (
  -- Best-known song length, measured from completed (full) plays (no API needed).
  SELECT track_name, artist_name,
         percentile(CASE WHEN end_reason_clean = 'completed' THEN ms_played END, 0.5) AS completed_ms
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND content_type = 'track' AND track_name IS NOT NULL AND artist_name IS NOT NULL
  GROUP BY track_name, artist_name
),
p AS (
  SELECT s.shuffle, s.start_reason_clean, s.ms_played, s.engagement_tier,
         COALESCE(tm.duration_ms, l.completed_ms) AS dur
  FROM spotify_dash.spotify.streaming_history_clean s
  LEFT JOIN spotify_dash.spotify.track_metadata tm
    ON s.spotify_track_uri = tm.spotify_track_uri
  LEFT JOIN lengths l
    ON s.track_name = l.track_name AND s.artist_name = l.artist_name
  WHERE s.date BETWEEN :start_date AND :end_date
    AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
)
SELECT
  COUNT(*) AS total,
  ROUND(100.0 * AVG(CASE WHEN shuffle = true THEN 1.0 ELSE 0 END), 1) AS shuffle_pct,
  ROUND(100.0 * AVG(CASE WHEN start_reason_clean IN ('manual_select', 'play_button')          THEN 1.0 ELSE 0 END), 1) AS chose_pct,
  ROUND(100.0 * AVG(CASE WHEN start_reason_clean IN ('user_skip_fwd', 'user_skip_back')        THEN 1.0 ELSE 0 END), 1) AS skipto_pct,
  ROUND(100.0 * AVG(CASE WHEN start_reason_clean IN ('autoplay', 'app_resume', 'remote_device') THEN 1.0 ELSE 0 END), 1) AS auto_pct,
  -- DEPTH axis: "full" = played 80%+ of the song's length (duration-relative, the
  -- same convention as the Attention Span slide), falling back to the absolute 'full'
  -- tier (2 min+) when a song's length isn't known. Fairer to short-song listeners.
  ROUND(100.0 * AVG(CASE
    WHEN dur IS NOT NULL AND dur > 0 THEN (CASE WHEN ms_played >= 0.80 * dur THEN 1.0 ELSE 0 END)
    ELSE (CASE WHEN engagement_tier = 'full' THEN 1.0 ELSE 0 END)
  END), 1) AS full_pct
FROM p
"""

PEAK_HOUR_SQL = f"""
SELECT {_LOCAL_HOUR} AS h, COUNT(*) AS c
FROM spotify_dash.spotify.streaming_history_clean
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
GROUP BY {_LOCAL_HOUR}
ORDER BY c DESC, h ASC
LIMIT 1
"""

_BASE = {
    (True, True): ("The Curator", "You pick your tracks and play them through."),
    (True, False): ("The Selector", "You hand-pick and steer the music, then bounce between tracks."),
    (False, True): ("The Cruiser", "You let autoplay steer and let songs play out."),
    (False, False): ("The Skimmer", "Autoplay drives and you skim — music as a backdrop."),
}


def _hour_label(h: int) -> str:
    if h == 0:
        return "12 AM"
    if h < 12:
        return f"{h} AM"
    if h == 12:
        return "12 PM"
    return f"{h - 12} PM"


def transform(results: dict[str, list[dict]]) -> dict:
    m = first_row(results["metrics"])
    total = num(m.get("total"))
    if not total:
        return {"archetype": "Not enough data",
                "tagline": "No listening in this window yet.",
                "traits": [], "recap": {"label": "Personality", "value": "—"}}

    chose = num(m.get("chose_pct"))
    skipto = num(m.get("skipto_pct"))
    auto = num(m.get("auto_pct"))
    shuffle = num(m.get("shuffle_pct"))
    full = num(m.get("full_pct"))

    ph = first_row(results["peak_hour"])
    peak_h = int(num(ph.get("h"))) if ph else None

    director = (chose + skipto) >= auto   # you steer at least as often as autoplay carries you
    deep = full >= 50                     # majority of plays are full (2 min+) listens
    name, tagline = _BASE[(director, deep)]

    if peak_h is not None:
        if peak_h >= 22 or peak_h < 5:
            name = "Night-Owl " + name
        elif 5 <= peak_h < 9:
            name = "Early-Bird " + name

    if shuffle >= 65:
        tagline += " Almost always on shuffle."
    elif shuffle <= 25:
        tagline += " Rarely on shuffle."

    return {
        "archetype": name,
        "tagline": tagline,
        # Every displayed trait is a decision driver, so the label is self-justifying:
        # autoplay% -> intent axis, full% -> depth axis, shuffle% -> tagline note,
        # prime time -> name prefix.
        "traits": [
            {"label": "autoplay-started", "value": f"{auto}%"},
            {"label": "heard in full", "value": f"{full}%"},
            {"label": "on shuffle", "value": f"{shuffle}%"},
            {"label": "prime time", "value": _hour_label(peak_h) if peak_h is not None else "—"},
        ],
        "recap": {"label": "Personality", "value": name},
    }


register(Slide(
    id="listening_personality",
    kind="personality",
    category="listening_behavior",
    title="",
    subtitle="",
    order=70,
    queries={"metrics": METRICS_SQL, "peak_hour": PEAK_HOUR_SQL},
    transform=transform,
))
