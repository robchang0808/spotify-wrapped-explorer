"""Insights Deep Dive - Your Happiest & Saddest Songs.

Two mirrored top-5 lists built from track valence (musical happiness, 0-100): the
sunniest songs you replay and the bluest, each ranked among songs you actually
returned to (>= 5 plays). Turns the radar's abstract "mood" axis into concrete,
named, shareable songs.

Needs track_audio_features (valence) -> hide_when_empty until enrichment has run.
Consolidates by (track_name, artist_name) so a song under several URIs isn't split.
"""
from __future__ import annotations

from ..base import Slide, register, first_row, num, commafy

# Songs you actually replayed (>= 5 plays >30s), with their average mood.
_SONGS_CTE = """
WITH songs AS (
  SELECT track_name, artist_name, COUNT(*) AS plays, ROUND(AVG(valence) * 100, 0) AS mood
  FROM spotify_dash.spotify.streams_full
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('partial', 'full')
    AND valence IS NOT NULL
    AND track_name IS NOT NULL AND artist_name IS NOT NULL
  GROUP BY track_name, artist_name
  HAVING COUNT(*) >= 5
)
"""

HAPPY_SQL = _SONGS_CTE + "SELECT * FROM songs ORDER BY mood DESC, plays DESC, track_name ASC LIMIT 5"
SAD_SQL = _SONGS_CTE + "SELECT * FROM songs ORDER BY mood ASC, plays DESC, track_name ASC LIMIT 5"

# Overall mood baseline (and a coverage gate): includes short plays.
BASELINE_SQL = """
SELECT ROUND(AVG(valence) * 100, 0) AS mood, COUNT(*) AS n
FROM spotify_dash.spotify.streams_full
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND valence IS NOT NULL
"""


def _items(rows: list[dict], section: str) -> list[dict]:
    return [{
        "rank": i,
        "section": section,
        "title": r.get("track_name"),
        "subtitle": f"{r.get('artist_name')} · {commafy(r.get('plays'))} plays",
        "metric": f"{int(num(r.get('mood')))}",
        "metric_unit": "mood",
    } for i, r in enumerate(rows, start=1)]


def transform(results: dict[str, list[dict]]) -> dict | None:
    base = first_row(results["baseline"])
    if not base or not num(base.get("n")):
        return None  # no valence coverage yet -> hide
    happy = results["happy"]
    # Make the two lists mutually exclusive: in a sparse slice (<10 qualifying songs)
    # the same track could otherwise top BOTH the sunniest and bluest lists.
    happy_keys = {(r.get("track_name"), r.get("artist_name")) for r in happy}
    sad = [r for r in results["sad"] if (r.get("track_name"), r.get("artist_name")) not in happy_keys]
    if not happy and not sad:
        return None
    items = _items(happy, "☀ Your sunniest songs") + _items(sad, "🌧 Your bluest songs")
    top = happy[0]["track_name"] if happy else (sad[0]["track_name"] if sad else "—")
    return {
        "headline": "The brightest & bleakest songs you replay",
        "items": items,
        "recap": {"label": "Sunniest song", "value": top},
    }


register(Slide(
    id="happiest_saddest",
    kind="top_list",
    category="insights_deep_dive",
    title="Happiest & saddest",
    subtitle="The brightest and bleakest tracks you played on repeat",
    order=100,
    queries={"happy": HAPPY_SQL, "sad": SAD_SQL, "baseline": BASELINE_SQL},
    transform=transform,
    hide_when_empty=True,
))
