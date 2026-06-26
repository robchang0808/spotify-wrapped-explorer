# 🎧 Spotify Wrapped Explorer

An interactive, **Spotify-Wrapped-style web app** built on Databricks. Point it at a
listener's Spotify export and it turns a user's Spotify streaming history into a full-screen, auto-advancing
**story deck** they can explore across any time window — year-to-date, the past 1/2/3
years, a specific calendar year, all-time, or a custom range.

APP DEMO LINK: https://drive.google.com/file/d/11Ntnncom-ikt20PEO3kjWrDxe9XDwFRM/view?usp=sharing 

> **Stack:** Databricks (Unity Catalog · Delta · Serverless SQL · Databricks Apps) ·
> Python · FastAPI · PySpark (ingestion) · vanilla JS/CSS (no frontend framework) ·
> deployed as a Databricks Asset Bundle. **35 insight "slides" across 5 categories**
> (plus 4 more that unlock with enrichment data), each a self-contained SQL query +
> Python transform.

The flow: **pick a time window → choose a category → watch its slides play as a story**,
ending in a recap of the highlights.

---

## Table of contents
- [Architecture](#architecture)
- [The five categories & their slides](#the-five-categories--their-slides)
- [How every stat is calculated (methodology)](#how-every-stat-is-calculated-methodology)
  - [Standardized rules (shared by all slides)](#standardized-rules-shared-by-all-slides)
  - [By The Numbers](#methodology--by-the-numbers) · [Listening Behavior](#methodology--listening-behavior) · [Music in Motion](#methodology--music-in-motion) · [Library Cleanup](#methodology--library-cleanup) · [Insights Deep Dive](#methodology--insights-deep-dive)
- [Run & deploy](#run--deploy)
- [Extending it (add a slide)](#extending-it-add-a-slide)
- [Load your own listening data](#load-your-own-listening-data)

---

## Architecture

```
Spotify export (JSON)         Databricks · Unity Catalog (spotify_dash.spotify)
 raw_files/streaming/ ─┐        Phase 2 ─▶ streaming_history
 raw_files/account/   ─┤ Phases  Phase 3 ─▶ library_tracks, playlist_tracks, search_queries
                       ├─ 1–5 ─▶ Phase 4 ─▶ streaming_history_clean (+ music/podcast/search views)
                       ┘        Phase 5 ─▶ streams_enriched
                                              │
                       (optional) Enrichment ─▶ track_audio_features, track_metadata, streams_full
                                              │
                       FastAPI app (app/) ──▶ /api/wrapped ──▶ JS story deck
```

- **Ingestion** — five Databricks notebooks ([`_workspace_export/`](_workspace_export/),
  `Phase1…Phase5`) clean the raw export into partitioned Delta tables.
- **Backend** — FastAPI in [`app/`](app/). Each *slide* owns its SQL (parameterized with
  `:start_date` / `:end_date`) plus a `transform`; the engine runs a chosen category's
  slides **concurrently** and returns JSON. Journeys are cached per `(category, [start, end])`.
- **Frontend** — a vanilla-JS story deck; a renderer registry (`static/js/renderers.js`)
  draws each slide by its `kind` (`stat`, `bars`, `top_list`, `trend`, `radar`,
  `when_you_listen`, `personality`, …).
- **Deploy** — a Databricks Asset Bundle ([`databricks.yml`](databricks.yml)); the app
  runs as its **own service principal** (no tokens in the repo).

Data model, tables, and column-level notes live in [`.claude/CLAUDE.md`](.claude/CLAUDE.md).

---

## The five categories & their slides

| Category | Theme | Slides |
| --- | --- | --- |
| 📊 **By The Numbers** | the headline totals | year totals · top artists · top tracks · top albums · most-replayed day · listening coverage · time in perspective |
| 🎧 **Listening Behavior** | *how* you listen | how you listen · when you listen · director vs passenger · skip trigger · attention span · where you listen · listening personality |
| 📈 **Music in Motion** | your year in time *(one-year windows)* | year in motion · busiest/quietest month · top artist monthly · your eras · artists you discovered · seasonal soundtrack · listening anniversary |
| 🧹 **Library Cleanup** | curate your saves | favorites · forgotten favorites · liked-but-skipped · gathering dust · should-be-liked · barely-saved artists · playlist snapshot |
| 🔬 **Insights Deep Dive** | deeper, audio-driven patterns | sound profile · sound across the day · energy by time of day · the 1% rule · marathon sessions · did you click? · happiest & saddest *(+ 4 enrichment-gated)* |

---

## How every stat is calculated (methodology)

Everything is derived from the listener's own export — no estimates or external
benchmarks. Each slide below lists **what it measures**, **how it's computed**, and the
shared rules it follows.

### Standardized rules (shared by all slides)

A play's `engagement_tier` is set at ingestion from how long it lasted: `ghost` (0 ms),
`accidental` (<5 s), `skip` (<30 s), `partial` (<2 min), `full` (2 min+). Three filters
are applied **consistently** depending on what a slide measures:

| Tag | Rule |
| --- | --- |
| **`RANK30`** | **Rankings** (any "top/most-played" list or concentration): a play counts only if it lasted **>30 s** (`engagement_tier IN ('partial','full')`), and items rank by **play count**. |
| **`TOTAL`** | **Totals** (time / days / streams): keep **all non-ghost** plays (a sub-30 s listen is still time) and **include podcasts** (no `content_type` filter). |
| **`BEHAVE`** | **Behavioral / profile** (how/when/where you listen): keep all non-ghost plays (`accidental/skip/partial/full`) — short plays are part of the behavior. |
| **`DEPTH`** | **Duration-relative depth**: classify a play by the **% of the song's length** it reached (length = `track_metadata.duration_ms`, else the median of that song's completed plays), falling back to the absolute tier when unknown. |
| **`TZ`** | **Local time**: `ts` is stored in UTC, so any time-of-day / weekday / calendar-day figure converts first via `from_utc_timestamp(ts, LOCAL_TZ)` (set per-deploy in `app.yaml`). |
| **`URI`** | **Multi-URI consolidation**: the same song exists under several `spotify_track_uri` (single vs album), so per-song counts/rates group by **`(track_name, artist_name)`**, not by URI. |
| **`LIBID`** | **Library by identity**: liked songs are matched on `(track_name, artist)` identity (not exact URI), since `library_tracks` holds only the one URI you saved. |
| **`AUDIO`** | Needs the **enrichment** tables (ReccoBeats audio features / track metadata); hidden until that data exists. |
| **`SEARCH`** / **`NOENRICH`** | Reads the search dataset / needs no enrichment at all. |

**Windows:** every window must span ≥ 3 months. **Music in Motion** is restricted to
one-year spans (the past 12 months or a complete past calendar year). All windows are
[stress-tested](app/_stress_test_windows.py) across presets, every calendar year, and custom ranges.

### Methodology — By The Numbers

- **Your Listening Totals** (`year_in_numbers`) — *total minutes/hours/days, plus unique
  artists/tracks/albums, total streams, and your longest gap between listens.* Sums
  `ms_played` and counts `DISTINCT date/artist/track/album` over the window; the longest
  gap is the max `DATEDIFF` over `LAG(date)`. `[TOTAL]`
- **Your Top Artists** (`top_artists`) — *5 most-played artists, with hours, unique
  tracks, and each artist's single biggest day.* `GROUP BY artist_name`, order by
  `COUNT(*)`. `[RANK30]`
- **Your Top Tracks** (`top_tracks`) — *5 most-played tracks, with minutes, completed
  listens, and the track's biggest day.* `full_listens` counts `end_reason_clean='completed'`.
  (Small top-N list — groups on URI, where a stray duplicate is only cosmetic.) `[RANK30]`
- **Your Top Albums** (`top_albums`) — *5 most-played albums by play count, with minutes.*
  `GROUP BY album_name, artist_name`. `[RANK30]`
- **On Heavy Rotation** (`most_replayed_day`) — *the most times you played one song on a
  single day.* Day = local calendar day; consolidates a song's URIs, then the max daily
  `COUNT(*)`. `[RANK30] [TZ] [URI]`
- **Days in Your Life** (`listening_coverage`) — *share of days in the window on which you
  listened at all.* `COUNT(DISTINCT date)` ÷ `(DATEDIFF(end,start)+1)`. `[BEHAVE]`
- **Put Another Way** (`time_in_perspective`) — *your total time, reframed as how many
  times you could replay your #1 song.* `total_ms ÷ (#1 song's median completed length)`.
  `[TOTAL] [RANK30]`

### Methodology — Listening Behavior

- **How You Listen** (`how_you_listen`) — *shares of shuffle vs intentional, completed vs
  skipped, offline, and your average listen length.* `SUM(CASE …)/COUNT(*)` over
  `streams_enriched`. `[BEHAVE]`
- **When You Listen** (`when_you_listen`) — *biggest day, peak hour, busiest weekday,
  per-weekday hours, and a 7×24 hour-by-weekday heatmap.* All time parts taken from the
  **local** wall-clock; hours = `SUM(ms_played)/3.6M`. `[BEHAVE] [TZ]`
- **Director or Passenger** (`director_vs_passenger`) — *share of plays you started
  yourself vs autoplay.* Buckets `start_reason_clean` into chose / skipped-to / autoplay.
  `[BEHAVE]`
- **Skipping Addiction?** (`skip_trigger`) — *when you skip, the median seconds first, plus
  the share within 5 s / 30 s.* `percentile(ms_played,0.5)` over `end_reason_clean='skipped_fwd'`
  (ghost plays excluded). `[BEHAVE]`
- **Your Attention Span** (`attention_span`) — *% of plays that are full (80%+ of the
  song), partial (10–80%), skipped (1–10%), or barely touched (<1%).* Classifies each
  play by fraction of song length. `[BEHAVE] [DEPTH] [URI]`
- **Where You Listen** (`where_you_listen`) — *device mix (iPhone / Mac / Android /
  Windows / Other).* `COUNT(*)` per folded `device` bucket. `[BEHAVE]`
- **Your Listening Personality** (`listening_personality`) — *a deterministic 2×2 archetype
  (Curator / Selector / Cruiser / Skimmer) + a Night-Owl/Early-Bird prefix + shuffle note.*
  INTENT = `(chose+skipped_to) ≥ autoplay`; DEPTH = `full_pct ≥ 50` (duration-relative).
  Every displayed trait is the number that drove the label. `[BEHAVE] [DEPTH] [URI] [TZ]`

### Methodology — Music in Motion

- **Your Year in Motion** (`year_in_motion`) — *hours per calendar month, as a line chart.*
  `SUM(ms_played)/3.6M` per month, LEFT-JOINed to a month spine so silent months show 0
  and the per-month average divides by the true span. `[TOTAL]`
- **Peaks and Valleys** (`busiest_quietest_month`) — *highest- and lowest-hours month.*
  Top/bottom month by hours (hides on an empty window). `[TOTAL]`
- **Month by Month** (`top_artist_monthly`) — *the #1 artist of each month, as a timeline.*
  `ROW_NUMBER() … PARTITION BY month ORDER BY plays DESC`, keep rank 1. `[RANK30]`
- **Your Eras** (`your_eras`) — *the 3 biggest stretches of consecutive months ruled by one
  artist.* Collapses **calendar-adjacent** same-#1-artist months into runs (a silent gap
  month doesn't bridge a run), top 3 by total plays. `[RANK30]`
- **Artists You Discovered** (`artists_stuck_faded`) — *artists first heard during the
  window, ranked by how many distinct months you kept playing them (months_active ≥ 2).*
  First-play is `MIN(ts)` over **all** history. `[BEHAVE]`
- **Seasonal Soundtrack** (`seasonal_soundtrack`) — *each season's top artist, top track,
  and total hours.* Season = hemisphere-aware `CASE` on month; hours is a **TOTAL** so it
  agrees with year_in_motion. `[RANK30] [TOTAL] [URI]`
- **Your Listening Anniversary** (`listening_anniversary`) — *all-time (ignores the window):
  years since your first listen, total streams, and your very first song.* Dates converted
  to local zone; years = `DATEDIFF(max,min)/365.25`. `[TOTAL] [TZ]`

### Methodology — Library Cleanup

- **Favorites** (`favorites`) — *top 10 liked songs by plays in the window.* Library matched
  by identity; `HAVING COUNT > 0` drops never-played likes. `[RANK30] [LIBID] [URI]`
- **Forgotten Favorites** (`forgotten_favorites`) — *bottom 10 liked songs by plays
  (including never-played, shown as 0).* Same as favorites but `ORDER BY plays ASC`, no
  `HAVING`. `[RANK30] [LIBID] [URI]`
- **Liked but Skipped** (`liked_but_skip`) — *liked songs with the highest skip rate, among
  saves played ≥ 5 times.* `skip_pct = SUM(skipped_fwd)/COUNT(*)` per song. `[BEHAVE] [LIBID] [URI]`
- **Gathering Dust** (`gathering_dust`) — *liked songs you've returned to least recently.*
  `MAX(date)` per saved song, ordered oldest-first; shown as days since. `[RANK30]`
- **Should Be Liked** (`should_be_liked`) — *top 10 most-played songs you have NOT saved.*
  `NOT EXISTS` in library by identity. `[RANK30] [LIBID] [URI]`
- **Loved but Barely Saved** (`artists_barely_saved`) — *artists you play a lot but saved
  few songs from.* Ranked by `plays ÷ (liked_songs + 1)`, artists with ≥ 30 plays. `[RANK30] [LIBID]`
- **Playlist Snapshot** (`playlist_perfection`) — *playlist count, unique songs (by song
  identity), biggest / smallest, and quietest (longest since a new track).* Not windowed.
  `[URI]`

### Methodology — Insights Deep Dive

*The first seven render whenever audio features / no enrichment are available; the last
four are coded but stay hidden until Spotify popularity & genre data is populated.*

- **Your Sound Profile** (`your_sound_profile`) — *a radar of your average audio features
  (energy / danceability / mood / acoustic / spoken / live), 0–1.* Play-weighted `AVG` of
  each ReccoBeats feature. `[BEHAVE] [AUDIO]`
- **Your Sound Across the Day** (`day_part_personas`) — *energy & mood per day-part
  (morning/afternoon/evening/late-night), crowning the most distinctive block as a persona
  — or "The All-Day Constant" if your sound barely shifts (swing < 8 pts).* `[BEHAVE] [TZ] [AUDIO]`
- **Energy by Time of Day** (`energy_by_time_of_day`) — *average track energy across the 24
  local hours.* Peak only considers hours with ≥ max(30, 2%) of plays (kills the
  tiny-sample "3 a.m. looks energetic" artifact). `[BEHAVE] [TZ] [AUDIO]`
- **The 1% Rule** (`one_percent_rule`) — *what share of all your plays come from your top
  1% of songs.* Per-song play histogram (no enrichment); top-1% = `ceil(songs × 0.01)`.
  `[RANK30] [URI]`
- **Marathon Sessions** (`marathon_sessions`) — *your longest unbroken binge — tracks
  back-to-back, duration, date — plus session count, median length, and that binge's #1
  artist.* Gap-and-island sessions (>30 min gap = new session). `[RANK30] [TZ]`
- **Did You Click?** (`did_you_click`) — *search-to-click funnel: share of real searches
  that led to a result click, plus totals and busiest search day.* From `search_queries_clean`.
  *(`had_click` = clicked a result, not necessarily a play; Spotify exports only ~90 days of
  searches, so this hides on older windows.)* `[TZ] [SEARCH]`
- **Happiest & Saddest** (`happiest_saddest`) — *mirrored top-5 sunniest / bluest songs by
  average valence, among songs played ≥ 5 times* (lists are mutually exclusive). `[RANK30] [URI] [AUDIO]`
- **Enrichment-gated** — **Music Age** (avg release year + decade mix; shown only when
  release-date coverage ≥ 40% of plays), **Your Genres** (top genres from artist tags),
  **Mainstream-o-meter** (avg Spotify popularity + your deepest cut), and **Ahead of the
  Curve** (now-popular songs you played early). These require the Spotify metadata the
  enrichment pipeline populates and are hidden until then.

---

## Run & deploy

```powershell
# Run locally (uses your Databricks CLI auth for warehouse access):
cd app
$env:DATABRICKS_WAREHOUSE_ID = "<your-warehouse-id>"
pip install -r requirements.txt
python main.py                       # http://localhost:8000

# Deploy to Databricks Apps:
databricks bundle deploy -t dev
databricks bundle run spotify_wrapped -t dev
```

The first deploy requires a one-time Unity Catalog `GRANT` to the app's service principal
— full deploy + grant runbook is in [`DEPLOY.md`](DEPLOY.md). Backend smoke tests:
[`app/_local_test.py`](app/_local_test.py) and [`app/_stress_test_windows.py`](app/_stress_test_windows.py).

---

## Extending it (add a slide)

A slide is a self-contained module — usually one file, no frontend change if it reuses an
existing renderer `kind`:

```python
# app/backend/slides/<category_id>/my_slide.py
from ..base import Slide, register, commafy

SQL = """
SELECT artist_name, COUNT(*) AS plays
FROM spotify_dash.spotify.streaming_history_clean
WHERE date BETWEEN :start_date AND :end_date
  AND engagement_tier IN ('partial','full')   -- the >30s ranking rule
GROUP BY artist_name ORDER BY plays DESC LIMIT 5
"""

def transform(results):
    rows = results["main"]
    return {
        "headline": "…",
        "items": [{"rank": i, "title": r["artist_name"],
                   "metric": commafy(r["plays"]), "metric_unit": "plays"}
                  for i, r in enumerate(rows, 1)],
        "recap": {"label": "Top artist", "value": rows[0]["artist_name"]} if rows else None,
    }

register(Slide(id="my_slide", kind="top_list", category="<category_id>",
               title="…", subtitle="…", order=80,
               queries={"main": SQL}, transform=transform, hide_when_empty=True))
```

Then add `from . import my_slide` to that category's `__init__.py`. The hub count and the
closing recap update automatically. A brand-new layout just needs a new
`RENDERERS.<kind>` in `static/js/renderers.js` (unknown kinds fall back to a JSON dump, so
a half-finished slide degrades gracefully). The `Slide` contract: `queries` are
parameterized with `:start_date`/`:end_date`; `transform(results)` returns the renderer's
JSON (+ optional `recap`); `order` sequences within the category; `hide_when_empty=True`
drops the slide when its transform returns nothing.

---

## Load your own listening data

The pipeline is **single-tenant** — it holds one listener at a time (every ingestion write
is `mode("overwrite")`; no `user_id`), so loading a new export simply replaces the previous
one. In short:

1. **Clear** both raw folders (`…/raw_files/streaming/` and `…/raw_files/account/`) — the
   ingestion globs and unions every file present, so old files must go first.
2. **Upload** the new export — `Streaming_History_Audio_*.json` to `streaming/`;
   `YourLibrary.json`, `Playlist*.json`, `SearchQueries.json` (+ optional aux) to `account/`.
3. **Re-run** the Phase 1→5 notebooks (each overwrites its tables).
4. **Set the locale** in [`app/app.yaml`](app/app.yaml) (`WRAPPED_LOCAL_TZ`, `WRAPPED_HEMISPHERE`).
5. **Redeploy + restart** the app (required — it caches journeys for the process lifetime).

The full step-by-step (where/how to upload in Databricks, the file-by-file table, and the
optional enrichment run) is in
[**DEPLOY.md → Load a different listener's data**](DEPLOY.md#load-a-different-listeners-data).

> Multi-user (many listeners at once) is intentionally not built — that would need a
> `user_id` threaded through every query, or a per-listener catalog/schema.
