# Spotify Wrapped Project

## What this is
An interactive, Spotify-Wrapped-style web app built on Databricks. Users explore
their listening analytics across selectable time windows (YTD, 2yr, 3yr, all-time,
custom). Data and pipelines live in Databricks; the app deploys via Databricks Apps.

## Databricks environment
- Host: https://dbc-0aa0d77d-b95b.cloud.databricks.com
- Catalog: spotify_dash
- Schema: spotify
- Access via the Databricks CLI (already authenticated). Use `databricks` commands
  to inspect schema, list tables, and deploy. You CANNOT query data directly —
  run CLI commands or notebooks and read the output.

## Key tables (schema spotify_dash.spotify)
Schemas below are VERIFIED via `databricks tables get` (2026-06-14). Only the
tables/columns listed here actually exist.

### streaming_history_clean (MANAGED) — richest table, core analytics source
~243k rows, partitioned by year. Has the cleaned/derived columns the views below
build on. Columns:
  spotify_track_uri, spotify_episode_uri, track_name, artist_name, album_name,
  episode_name, episode_show_name, audiobook_title/uri, audiobook_chapter_title/uri,
  ms_played, minutes_played (double), ts (timestamp), date, year, month, hour,
  day_of_week, content_type, conn_country, platform, device, ip_addr,
  offline, offline_timestamp, incognito_mode, shuffle, skipped,
  reason_start, reason_end, start_reason_clean, end_reason_clean,
  engagement_tier, ios_model (int).

### streaming_history (MANAGED) — raw-ish, NO derived columns
Same base columns as _clean BUT MISSING: engagement_tier, device,
start_reason_clean, end_reason_clean, ios_model. Don't use for engagement analysis.

### music_streams (VIEW) — tracks only
Definition: `SELECT * FROM streaming_history WHERE content_type='track' AND
track_name IS NOT NULL AND artist_name IS NOT NULL`.
⚠️ IMPORTANT: built on streaming_history, NOT streaming_history_clean, so it has
NO engagement_tier / device / *_reason_clean columns. For any engagement_tier or
skip/end-reason analysis, use streams_enriched or streaming_history_clean instead.

### streams_enriched (VIEW) — PREFER THIS for music engagement analysis
Definition: streaming_history_clean filtered to content_type='track', LEFT JOINed
to library_tracks and playlist_tracks on spotify_track_uri. Has the full _clean
column set PLUS is_saved (boolean), is_in_playlist (boolean). This is the table
that actually has engagement_tier — use it for "meaningful listen" filters.

### podcast_streams (VIEW)
`SELECT * FROM streaming_history WHERE content_type='podcast' AND episode_name IS
NOT NULL`. Same caveat as music_streams (no _clean derived columns).

### library_tracks (MANAGED) — ~980 rows, liked songs
Columns: artist, album, track_name, spotify_track_uri.
NOTE: columns are `artist`/`album` (NOT artist_name/album_name). Join key:
spotify_track_uri.

### playlist_tracks (MANAGED)
Columns: playlist_name, last_modified (string), followers (int),
spotify_track_uri, track_name, artist_name, album_name, added_date (date).

### search_queries (MANAGED) / search_queries_clean (VIEW)
Base: search_time (timestamp), search_query, search_platform, query_length (int),
had_click (boolean), searchInteractionURIs (array<string>).
The _clean view adds: is_partial (boolean, query length <= 2),
platform_clean (lowercased; '' -> 'unknown'). Prefer the _clean view.

### video_history (MANAGED) — DIFFERENT column names
Uses raw Spotify export names: master_metadata_track_name,
master_metadata_album_artist_name, master_metadata_album_album_name
(NOT track_name/artist_name/album_name). Has year, content_type, minutes_played
but NO month/hour/day_of_week/date/engagement_tier.

### Small lookup/aux tables
- marquee_campaigns (MANAGED): artist_name, listener_segment.
- inferences (MANAGED): inference_label, category.
- daily_capsule (MANAGED): date, stream_count (int), seconds_played (int).

### Enrichment tables (schema pre-created EMPTY; populated by the Enrichment Pipeline)
track_metadata, track_artists, artist_metadata, artist_genres, track_audio_features,
and the joined streams_full view exist as EMPTY Delta tables / a view (pre-created so
the app's queries validate and the enrichment slides hide gracefully). They are
populated by the **Enrichment Pipeline** notebook (Spotify Dashboard/Enrichment
Pipeline; source in app/backend/slides/insights_deep_dive/enrichment/). Until it's run
they're empty — treat columns as nullable. The pipeline is idempotent/resumable,
test-first (mode=test → 10 tracks, then mode=full), pre-creates its tables, dedups on
write, and needs Spotify app creds in a Databricks secret scope (default `spotify`:
keys client_id/client_secret) + compute with outbound internet.
- Spotify /v1/audio-features is DEPRECATED (403). Audio features come from ReccoBeats:
  GET https://api.reccobeats.com/v1/audio-features?ids=<comma spotify ids> (no auth).
  Response wrapper is `content[]`; the Spotify id is in each item's `href`
  ("open.spotify.com/track/<id>"), NOT the `id` field (that's a ReccoBeats UUID);
  misses are absent and order is not preserved. ~80% audio coverage is normal.
- Genres/popularity/release dates: Spotify /v1/tracks + /v1/artists (Client-Credentials).
  ⚠️ The BATCH endpoints (/v1/tracks?ids=, /v1/artists?ids=, ≤50/req) require Spotify
  Extended Quota Mode; development-mode apps only have the single-resource endpoints
  (/v1/tracks/{id}, /v1/artists/{id}) and return 403 Forbidden on ?ids= (token + search
  still work — it's endpoint-specific, not an auth failure). The pipeline's Spotify
  client tries batch, then auto-falls-back to per-id GETs on the first 403 (slower).
  Artist ids come from the track responses (we only store names).
- App SP has schema-level SELECT, so new enrichment tables are readable with no grant.

## Critical conventions
- engagement_tier: 'ghost' (0ms), 'accidental' (<5s), 'skip' (<30s),
  'partial' (<2min), 'full' (2min+).
  ⚠️ engagement_tier exists ONLY on streaming_history_clean and streams_enriched
  (not on music_streams). Use streams_enriched for music engagement analysis.
- CALCULATION STANDARD (the "30-second rule", applied consistently across ALL
  slide categories — see each slide's inline comment):
  • RANKINGS — any top/most-played list, concentration, or play-weighted ranking of
    songs/artists/albums/genres (top_tracks, top_artists, top_albums,
    most_replayed_day, the #1-song in time_in_perspective, your_genres,
    one_percent_rule, ahead_of_the_curve, favorites, forgotten_favorites,
    should_be_liked, artists_barely_saved, top_artist_monthly, your_eras,
    seasonal_soundtrack) count a play ONLY if it lasted >30s, i.e.
    WHERE engagement_tier IN ('partial','full'); and rank artists/tracks/albums/
    genres by PLAY COUNT (not minutes/hours/ms).
  • TOTALS — total listening time/days/streams (year_in_numbers, the totals CTE in
    time_in_perspective, busiest_quietest_month, year_in_motion, the per-season
    hours in seasonal_soundtrack, listening_anniversary) KEEP all non-ghost plays
    (a sub-30s listen is still listening time) and INCLUDE podcasts (no content_type
    filter).
  • BEHAVIORAL/PROFILE — how/when/where you listen, skip rate, attention-span tier
    mix, personality, retention/recency, and play-weighted profile averages
    (your_sound_profile, energy_by_time_of_day, music_age, mainstream_o_meter,
    skip_trigger, attention_span, how_you_listen, when_you_listen, where_you_listen,
    listening_personality, director_vs_passenger, liked_but_skip, gathering_dust,
    artists_stuck_faded) KEEP the broad filter IN ('accidental','skip','partial',
    'full') — they intentionally include short plays.
  NEVER filter to only 'full' for aggregates — it distorts time-per-artist.
- DURATION-RELATIVE DEPTH (attention_span + listening_personality DEPTH axis ONLY):
  these classify each play by % of the SONG'S LENGTH played — barely <1%, skipped
  1–10%, partial 10–80%, full 80%+ — because absolute seconds mislabel short songs
  (a fully-played 90s song is "full", not "partial"). Song length =
  COALESCE(track_metadata.duration_ms, median of that song's COMPLETED plays via
  percentile(... end_reason_clean='completed' ...)); falls back to the absolute
  engagement_tier when no length is known (so it's accurate even with no enrichment
  — ~96% coverage from completed plays alone). Spotify duration needs commercial
  Extended Quota (unavailable for personal apps); Deezer's free keyless API maps
  ISRC→duration as an alternative if fuller coverage is wanted. This is deliberately
  NOT applied to rankings/totals: their >30s "counts as a play" filter
  (engagement_tier IN ('partial','full')) is unchanged — a duration-relative count
  (≥10% of song) would admit MORE marginal plays, not fewer, so it adds no accuracy
  there and would perturb established ranking numbers.
- Join key across tables: spotify_track_uri. NOTE library_tracks uses `artist`/
  `album` column names while other tables use `artist_name`/`album_name`.
- TIMEZONE: `ts` is UTC and the warehouse session tz is UTC, so the stored
  `hour`/`date`/`day_of_week` columns are UTC. For any time-of-day or day-of-week
  analysis, convert first: `from_utc_timestamp(ts, 'America/Los_Angeles')` (PST/PDT,
  the listener's home zone). The app centralizes this as `base.LOCAL_TZ`, which now
  reads the `WRAPPED_LOCAL_TZ` env var (set per-deploy in app.yaml; default
  America/Los_Angeles) so each listener's export gets its own zone; seasons are
  hemisphere-aware via `WRAPPED_HEMISPHERE` (base.season_case_sql/SEASON_ORDER).
  Skipping the conversion makes the heatmap look like heavy pre-dawn listening with
  an empty afternoon.
- end_reason_clean='skipped_fwd' = a skip; 'completed' = full listen.
- Window functions cannot be nested inside aggregates — compute LAG/etc in a
  subquery, aggregate in the outer query.

## Hard gotcha: Spotify API
- /audio-features and /audio-analysis are DEPRECATED for new apps (403).
  Do NOT write code against them.
- Available: GET /v1/tracks (metadata) and GET /v1/artists (genres).
- Audio features come from ReccoBeats API (free, keyed by Spotify track ID).

## The web app (app/)
- Live: https://spotify-wrapped-explorer-7474648145901929.aws.databricksapps.com
- Stack: FastAPI backend (JSON API) + vanilla-JS story-deck frontend. Deployed as
  Databricks App `spotify-wrapped-explorer` via the bundle resource in databricks.yml.
- Flow: intro (pick time window) -> hub (5 category boxes) -> deck (that
  category's slides) -> back to hub. Categories: By The Numbers (7 slides:
  year_in_numbers, top_artists, top_tracks, top_albums, most_replayed_day,
  listening_coverage, time_in_perspective), Listening Behavior (7 slides:
  how_you_listen, when_you_listen, director_vs_passenger, skip_trigger,
  attention_span, where_you_listen, listening_personality), Library Cleanup
  (7 slides: favorites, forgotten_favorites, liked_but_skip, gathering_dust,
  should_be_liked, artists_barely_saved, playlist_perfection), Music in Motion
  (7 slides: year_in_motion, busiest_quietest_month, top_artist_monthly, your_eras,
  artists_stuck_faded, seasonal_soundtrack, listening_anniversary), Insights Deep
  Dive (11 REGISTERED slides; 7 render on current data). The 7 robust/visible ones:
  your_sound_profile + energy_by_time_of_day + day_part_personas + happiest_saddest
  (need track_audio_features, ~84% play coverage), one_percent_rule + marathon_sessions
  (no enrichment) and did_you_click (search_queries_clean). The 4 hidden ones are
  data-starved: music_age (gated — needs release-year coverage >= 40% of plays; only
  ~2.4% now), and your_genres / mainstream_o_meter / ahead_of_the_curve (need Spotify
  genres+popularity, currently 0 rows). All are hide_when_empty / coverage-gated, so
  the section degrades gracefully. NOTE: day_part_personas is ADAPTIVE — it only names
  a time-of-day persona when the block-to-block energy/mood swing is >= 8 points, else
  it honestly reports a consistent all-day sound (this listener's blocks are ~flat).
  The hub badge counts only the 7 LIVE slides: the 4 data-starved ones (music_age,
  your_genres, mainstream_o_meter, ahead_of_the_curve) set counts_in_badge=False so
  they're excluded from the badge until their data lands (Slide.counts_in_badge,
  summed in engine._categories_payload).
- Window rules (windows.py + engine + app.js): every window must span >= 3 months
  (span_months>=3) else build_journey raises "Please choose a time period longer
  than 3 months." (NOT surfaced in the UI upfront — only prompted on selecting a
  too-short window, e.g. YTD early in the year). A Category may set `allowed_windows`
  (supports a trailing-* wildcard, e.g. "year-*" matches any calendar-year window;
  Music in Motion = ("1y","year-*")) plus an optional `window_hint` shown on the
  locked hub box + in the backend error (Music in Motion = "One year time span
  only"). A window-gated category ALSO requires the window to be a COMPLETE span
  fully covered by data (min_date <= start AND end <= max_date), so a partial
  current year (e.g. 2026 Jan–May) is rejected even though it's a year selection;
  "1y" always satisfies this. So Music in Motion = Past 12 months OR any COMPLETE
  past calendar year. The hub locks the box (showing window_hint) and the backend
  rejects mismatches; its listening_anniversary slide ignores the window (all-time).
  Months use DATE_TRUNC('MONTH', date).
- Multi-URI gotcha: the same song exists under multiple spotify_track_uri (single
  vs album). For library/"should be liked" logic AND any per-song aggregate or
  concentration metric, consolidate by (track_name, artist) identity, not by uri,
  or counts fragment and already-liked songs get mislabeled. Slides that consolidate
  by (track_name, artist_name) for exactly this reason: one_percent_rule,
  ahead_of_the_curve, mainstream_o_meter (deep cut), happiest_saddest, most_replayed_day,
  favorites, forgotten_favorites, liked_but_skip, should_be_liked, and
  playlist_perfection's "unique songs" count. For the library slides, also MATCH the
  library by identity (EXISTS / join on track_name+artist), not by exact uri, since
  library_tracks holds only the one uri you liked. ONLY genuinely cosmetic top-N lists
  ranked DESC (top_tracks) may group on uri — a stray duplicate just nudges the tail;
  but any ASC "fewest"/rate/count ranking is load-bearing and MUST consolidate.
  library_tracks rows ARE unique per uri.
- Reusable renderer kinds: `stat` (hero number + optional stat grid + optional bar;
  a numeric hero.value count-up-animates AND gets a thousands separator — pass a
  string for years/ids so they render verbatim), `bars` (headline + labeled % bars +
  optional caption pill), `top_list` (rank optional — omit for chronological
  timelines), `when_you_listen`, `personality` (archetype name + tagline + trait
  grid), `trend` (monthly line/area chart), `radar` (SVG spider chart; axes:
  [{label, value 0..1}] — used by your_sound_profile).
- Deck topbar (static/index.html + app.js): back (←) · window chip · pause/play
  (⏸/▶, also toggled by Space) · restart (↺). Autoplay advances every SLIDE_MS;
  pause freezes the dwell timer; the deck intentionally stops on the last slide.
- listening_personality archetype = 2x2 [intent: (chose+skipped_to) >= autoplay;
  depth: full_pct >= 50] + Night-Owl/Early-Bird prefix (peak local hour) + shuffle
  note. Every metric shown on the slide is a decision driver (self-justifying).
- Architecture: slides live in per-category folders app/backend/slides/<category_id>/.
  Each "slide" is a self-contained module (SQL parameterized by :start_date/:end_date
  + a transform; transform may emit an optional `recap` {label,value} the closing
  slide collects). Categories are defined in slides/categories.py. The engine runs a
  chosen category's slides concurrently and returns JSON; the frontend renderer
  registry (static/js/renderers.js) draws each slide by its `kind`. API:
  /api/meta (windows + categories), /api/wrapped?window=..&category=...
  Adding a slide = drop a module in the category folder with category="<id>" + import
  it in that folder's __init__.py (+ optional renderer). Adding a category = entry in
  categories.py + a folder. Full guide: README.md (the consolidated project readme).
- Windows: ytd, 1y/2y/3y, all, year-YYYY, custom range. Resolved in backend/windows.py
  against the data's max date (2026-05-28), not today.
- App service principal: client id 2f8a4860-6049-40c8-a4ad-a9430ae1f7ff. It has been
  granted USE CATALOG / USE SCHEMA / SELECT on spotify_dash.spotify (required — the
  warehouse CAN_USE resource alone does NOT grant UC data access).
- Local backend smoke test: app/_local_test.py (set DATABRICKS_WAREHOUSE_ID first).

## Deploy
- App deploys via Databricks Apps using an Asset Bundle (databricks.yml).
- Attach the SQL warehouse as an app RESOURCE — the app authenticates as its
  own service principal. Do NOT put a personal access token in secrets.toml.
- Full runbook (incl. the mandatory post-deploy UC grant): DEPLOY.md.
  Redeploy after changes: `databricks bundle deploy -t dev` then
  `databricks bundle run spotify_wrapped -t dev`.
- Warehouse id: 45e6e531f84efbd1 (Serverless Starter, 2X-Small).

## Ingestion + expandability (single-tenant)
- Raw Spotify export → tables via workspace notebooks **Phase 1–5** (Data Upload →
  Streaming Ingestion → Account Ingestion → Data Cleaning → Join Tables); sources
  mirrored in `_workspace_export/PhaseN_*.py`. Raw files live in the volumes
  `/Volumes/spotify_dash/spotify_raw/raw_files/{streaming,account}` (hardcoded).
- SINGLE-TENANT by construction: every ingestion write is `mode("overwrite")` and
  there is NO `user_id` column — the tables hold one listener at a time. Onboarding a
  different listener = CLEAR both raw folders first (the reads glob+union every file, so
  leftover files would merge two people's data), upload the new export, re-run Phases 1–5,
  set WRAPPED_LOCAL_TZ / WRAPPED_HEMISPHERE in app.yaml, redeploy (the app caches
  meta+journeys for the process lifetime, so a restart is REQUIRED after a data swap).
  Full step-by-step (where/how to upload in Databricks) is in the root README.md.
- Ingestion is robust to plausible same-format variation: Phase 3 guards the optional
  account files (Marquee/Inferences/YourSoundCapsule/SearchQueries — skipped/empty if
  absent) and globs `Playlist*.json`; Phase 2 guards absent Video history. The
  enrichment catalog (track_metadata/audio-features) is universal and safe to share
  across listeners.
- True MULTI-USER (many listeners at once) is NOT built — would need a user_id
  threaded through every query + an in-app selector, or a per-listener catalog/schema.

## How I want you to work
- Before writing queries, verify column names with `databricks tables get` rather
  than assuming.
- Show me a plan before multi-step or destructive operations.
- Test scripts on a small sample (e.g. 10 tracks) before full runs.