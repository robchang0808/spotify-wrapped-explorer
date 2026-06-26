"""Insights Deep Dive - Your Sound Profile.

A radar of your average audio features (play-weighted across the window), from
ReccoBeats via the enrichment pipeline. Hidden until track_audio_features has data.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num

SQL = """
SELECT
  ROUND(AVG(energy), 3)        AS energy,
  ROUND(AVG(danceability), 3)  AS danceability,
  ROUND(AVG(valence), 3)       AS valence,
  ROUND(AVG(acousticness), 3)  AS acousticness,
  ROUND(AVG(speechiness), 3)   AS speechiness,
  ROUND(AVG(liveness), 3)      AS liveness,
  COUNT(*)                     AS n
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND energy IS NOT NULL
"""


def transform(results: dict[str, list[dict]]) -> dict | None:
    r = first_row(results["main"])
    if not r or not num(r.get("n")):
        return None  # enrichment not run yet / no audio coverage -> hide
    energy = num(r.get("energy"))
    dance = num(r.get("danceability"))
    valence = num(r.get("valence"))
    # A light, honest one-liner from the two most defining axes.
    mood = "upbeat" if valence >= 0.5 else "moody"
    drive = "high-energy" if energy >= 0.6 else ("mellow" if energy < 0.4 else "mid-tempo")
    return {
        "headline": f"Your sound: {drive}, {mood}",
        "axes": [
            {"label": "Energy", "value": energy},
            {"label": "Dance", "value": dance},
            {"label": "Mood", "value": valence},
            {"label": "Acoustic", "value": num(r.get("acousticness"))},
            {"label": "Spoken", "value": num(r.get("speechiness"))},
            {"label": "Live", "value": num(r.get("liveness"))},
        ],
        "recap": {"label": "Your sound", "value": f"{drive}, {mood}"},
    }


register(Slide(
    id="your_sound_profile",
    kind="radar",
    category="insights_deep_dive",
    title="Your sound profile",
    subtitle="The shape of what you listen to",
    order=10,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
))
