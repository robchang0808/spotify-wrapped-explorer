"""Listening Behavior - Attention Span.

How deeply you listen, measured as **percentage of each song's length actually
played** — so a 90-second song heard start-to-finish counts as a FULL listen, not a
"partial" the way fixed-second thresholds would score it.

  full       = 80%+ of the song
  partial    = 10% – 80%
  skipped    = 1%  – 10%
  barely     = under 1%

Song length comes from the best source available, per track, in this order:
  1. track_metadata.duration_ms  (Spotify catalog length, if the enrichment ran)
  2. the median of your own COMPLETED plays of the song — a completed play ran the
     track to its end, so its ms_played IS the song length (no API/quota needed).
  3. if neither exists (a song you've never once finished — e.g. always skipped, or
     a podcast), fall back to the absolute engagement_tier so the slide is never
     empty or wrong; those are genuinely short plays anyway.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num

SQL = """
WITH lengths AS (
  -- Best-known length per song identity, measured from completed (full) plays.
  SELECT track_name, artist_name,
         percentile(CASE WHEN end_reason_clean = 'completed' THEN ms_played END, 0.5) AS completed_ms
  FROM spotify_dash.spotify.streaming_history_clean
  WHERE date BETWEEN :start_date AND :end_date
    AND content_type = 'track' AND track_name IS NOT NULL AND artist_name IS NOT NULL
  GROUP BY track_name, artist_name
),
plays AS (
  SELECT s.ms_played, s.engagement_tier AS tier,
         COALESCE(tm.duration_ms, l.completed_ms) AS dur
  FROM spotify_dash.spotify.streaming_history_clean s
  LEFT JOIN spotify_dash.spotify.track_metadata tm
    ON s.spotify_track_uri = tm.spotify_track_uri
  LEFT JOIN lengths l
    ON s.track_name = l.track_name AND s.artist_name = l.artist_name
  WHERE s.date BETWEEN :start_date AND :end_date
    AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
),
cat AS (
  SELECT
    CASE
      WHEN dur IS NULL OR dur <= 0 THEN          -- no length known: fall back to the time-based tier
        CASE tier WHEN 'full' THEN 'full' WHEN 'partial' THEN 'partial'
                  WHEN 'skip' THEN 'skipped' ELSE 'barely' END
      WHEN ms_played >= 0.80 * dur THEN 'full'    -- % of the actual song length
      WHEN ms_played >= 0.10 * dur THEN 'partial'
      WHEN ms_played >= 0.01 * dur THEN 'skipped'
      ELSE 'barely'
    END AS category
  FROM plays
)
SELECT
  ROUND(100.0 * AVG(CASE WHEN category = 'full'    THEN 1.0 ELSE 0 END), 1) AS full_pct,
  ROUND(100.0 * AVG(CASE WHEN category = 'partial' THEN 1.0 ELSE 0 END), 1) AS partial_pct,
  ROUND(100.0 * AVG(CASE WHEN category = 'skipped' THEN 1.0 ELSE 0 END), 1) AS skip_pct,
  ROUND(100.0 * AVG(CASE WHEN category = 'barely'  THEN 1.0 ELSE 0 END), 1) AS barely_pct
FROM cat
"""


def transform(results: dict[str, list[dict]]) -> dict:
    r = first_row(results["main"])
    full = num(r.get("full_pct"))
    partial = num(r.get("partial_pct"))
    skip = num(r.get("skip_pct"))
    barely = num(r.get("barely_pct"))
    if full >= 50:
        headline = "You're a deep listener"
    elif (skip + barely) >= 50:
        headline = "You're a sampler"
    else:
        headline = "A bit of both"
    return {
        "headline": headline,
        "bars": [
            {"label": "Full listens (80%+ of song)", "pct": full},
            {"label": "Partial (10–80%)", "pct": partial},
            {"label": "Skipped (1–10%)", "pct": skip},
            {"label": "Barely touched (<1%)", "pct": barely},
        ],
        "recap": {"label": "Full listens", "value": f"{full}%"},
    }


register(Slide(
    id="attention_span",
    kind="bars",
    category="listening_behavior",
    title="Your attention span",
    subtitle="How far into a song you usually get",
    order=50,
    queries={"main": SQL},
    transform=transform,
))
