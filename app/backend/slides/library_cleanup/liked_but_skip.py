"""Library Cleanup - Liked But Skip Anyway.

Liked songs you skip past most often (highest skip rate), among likes you played
at least 5 times in the window so the rate is meaningful. Prime unlike candidates.

Aggregate the whole song by (track_name, artist_name) identity, NOT spotify_track_uri,
and match the library by identity (EXISTS): a recording split across single+album URIs
would otherwise have its plays/skips split — failing the >=5 gate or computing the
skip rate over only a fragment of the song's plays. Matches should_be_liked's pattern.
"""
from __future__ import annotations

from ..base import Slide, register, num, commafy

SQL = """
SELECT
  s.track_name, s.artist_name,
  COUNT(*) AS plays,
  SUM(CASE WHEN s.end_reason_clean = 'skipped_fwd' THEN 1 ELSE 0 END) AS skips,
  ROUND(100.0 * SUM(CASE WHEN s.end_reason_clean = 'skipped_fwd' THEN 1 ELSE 0 END) / COUNT(*), 0) AS skip_pct
FROM spotify_dash.spotify.streaming_history_clean s
WHERE s.date BETWEEN :start_date AND :end_date
  AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
  AND s.track_name IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM spotify_dash.spotify.library_tracks l
    WHERE l.track_name = s.track_name AND l.artist = s.artist_name
  )
GROUP BY s.track_name, s.artist_name
HAVING COUNT(*) >= 5
ORDER BY skip_pct DESC, plays DESC, s.track_name ASC
LIMIT 10
"""


def transform(results: dict[str, list[dict]]) -> dict:
    rows = results["main"]
    if not rows:
        return {"items": [], "headline": "Not enough plays to tell yet"}
    items = [{
        "rank": i,
        "title": r.get("track_name"),
        "subtitle": r.get("artist_name"),
        "metric": f"{int(num(r.get('skip_pct')))}",
        "metric_unit": "% skipped",
        "footnote": f"{commafy(r.get('skips'))} skips of {commafy(r.get('plays'))} plays",
    } for i, r in enumerate(rows, start=1)]
    return {
        "items": items,
        "headline": "Liked… but you skip them anyway",
        "recap": {"label": "Most-skipped like", "value": rows[0]["track_name"]},
    }


register(Slide(
    id="liked_but_skip",
    kind="top_list",
    category="library_cleanup",
    title="Liked, but skipped",
    subtitle="Check that you actually like these...?",
    order=30,
    queries={"main": SQL},
    transform=transform,
))
