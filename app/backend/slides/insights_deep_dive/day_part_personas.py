"""Insights Deep Dive - Your Day-Part Personas.

Splits the local day into Morning (5-11), Afternoon (12-17), Evening (18-23) and
Late-Night (0-4), computes each block's play-weighted energy + mood (valence), and
crowns the block whose sound is most extreme vs your all-day baseline as your
defining persona. Audio x time: a single shareable identity ("your 1am self").

Needs track_audio_features (energy/valence) -> hide_when_empty until enrichment has
run. UTC must be converted to the listener's local zone BEFORE bucketing the hour.
"""
from __future__ import annotations

from ..base import Slide, register, num, LOCAL_TZ

_LOCAL_HOUR = f"HOUR(from_utc_timestamp(ts, '{LOCAL_TZ}'))"

SQL = f"""
SELECT block,
       ROUND(AVG(energy) * 100, 0)  AS energy,
       ROUND(AVG(valence) * 100, 0) AS mood,
       COUNT(*) AS n
FROM (
  SELECT CASE
           WHEN {_LOCAL_HOUR} BETWEEN 5 AND 11  THEN 'Morning'
           WHEN {_LOCAL_HOUR} BETWEEN 12 AND 17 THEN 'Afternoon'
           WHEN {_LOCAL_HOUR} BETWEEN 18 AND 23 THEN 'Evening'
           ELSE 'Late-Night'
         END AS block,
         energy, valence
  FROM spotify_dash.spotify.streams_full
  WHERE date BETWEEN :start_date AND :end_date
    AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
    AND energy IS NOT NULL AND valence IS NOT NULL
)
GROUP BY block
"""

_ORDER = {"Morning": 0, "Afternoon": 1, "Evening": 2, "Late-Night": 3}
# (energy >= baseline, mood >= baseline) -> persona word, relative to YOUR own day.
_PERSONA = {(True, True): "Hype", (True, False): "Storm",
            (False, True): "Glow", (False, False): "Wind-Down"}


# Minimum block-to-block swing (0-100 points, on energy OR mood) for a "persona" to
# be a real distinction rather than noise. Below this, the honest finding is that the
# listener's sound barely changes across the day.
MIN_SWING = 8


def transform(results: dict[str, list[dict]]) -> dict | None:
    rows = [r for r in results["main"] if r.get("block")]
    total = sum(int(num(r.get("n"))) for r in rows)
    if not rows or not total:
        return None  # no audio coverage yet -> hide

    # Play-weighted baseline across the whole day.
    be = sum(num(r.get("energy")) * num(r.get("n")) for r in rows) / total
    bv = sum(num(r.get("mood")) * num(r.get("n")) for r in rows) / total

    # Winner = the block farthest from baseline in (energy, mood) space, but only
    # among blocks with a meaningful share of plays so a sparse 4am hour can't win
    # on noise.
    floor = max(30, 0.05 * total)
    eligible = [r for r in rows if num(r.get("n")) >= floor] or rows
    win = max(eligible, key=lambda r: (num(r.get("energy")) - be) ** 2 + (num(r.get("mood")) - bv) ** 2)
    we, wv = int(num(win.get("energy"))), int(num(win.get("mood")))
    block = win.get("block")

    # How much do the day-parts actually differ? Largest spread on either axis.
    es = [num(r.get("energy")) for r in eligible]
    ms = [num(r.get("mood")) for r in eligible]
    swing = max(max(es) - min(es), max(ms) - min(ms))

    by_block = {r.get("block"): r for r in rows}
    # Each block: energy then mood, stacked at the same size, above its time-of-day.
    traits = [{
        "lines": [f"{int(num(by_block[b].get('energy')))} energy",
                  f"{int(num(by_block[b].get('mood')))} mood"],
        "label": b.replace("-", " "),
    } for b in sorted(by_block, key=lambda b: _ORDER.get(b, 9))]

    if swing >= MIN_SWING:
        persona = _PERSONA[(we >= be, wv >= bv)]
        archetype = f"The {block} {persona}"
        tagline = (f"At {block.replace('-', ' ').lower()}, your music runs {we}/100 energy and "
                   f"{wv}/100 mood — the part of day your taste shifts most.")
    else:
        # No real swing: the honest (and itself interesting) read is consistency.
        archetype = "The All-Day Constant"
        tagline = (f"Your sound barely shifts — about {round(be)}/100 energy and {round(bv)}/100 mood "
                   f"whether it's dawn or 3am. Same you, all day.")

    return {
        "eyebrow": "Your sound across the day",
        "archetype": archetype,
        "tagline": tagline,
        "traits": traits,
        "footnote": [
            "On a scale of 0 to 100",
            "Energy ranges from low to high",
            "Mood ranges from bleak to bright",
        ],
        "recap": {"label": "Sound across the day", "value": archetype},
    }


register(Slide(
    id="day_part_personas",
    kind="personality",
    category="insights_deep_dive",
    title="Your sound across the day",
    subtitle="How your sound shifts — or holds steady — from dawn to 3am",
    order=20,
    queries={"main": SQL},
    transform=transform,
    hide_when_empty=True,
))
