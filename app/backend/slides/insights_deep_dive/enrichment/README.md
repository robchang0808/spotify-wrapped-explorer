# Enrichment Pipeline

Fetches external metadata for your tracks/artists and writes the Delta tables the
**Insights Deep Dive** slides build on. Lives here so the deep-dive insights and the
data they depend on stay together.

The pipeline is a **Databricks notebook** (`enrichment_pipeline.py`, deployed to the
workspace as `Spotify Dashboard/Enrichment Pipeline`). It is **not** part of the
FastAPI app runtime — the app only *reads* the tables it produces.

## What it builds (in `spotify_dash.spotify`)
| Table | Contents | Source |
| --- | --- | --- |
| `track_metadata` | popularity, release date/year, duration, explicit, album, primary artist | Spotify `/v1/tracks` |
| `track_artists` | track_id → artist_id (a track can have several artists) | Spotify `/v1/tracks` |
| `artist_metadata` | artist popularity, followers | Spotify `/v1/artists` |
| `artist_genres` | artist_id → genre (one row per genre) | Spotify `/v1/artists` |
| `track_audio_features` | energy, danceability, valence, tempo, acousticness, … | **ReccoBeats** |
| `streams_full` (VIEW) | `streams_enriched` + all of the above, joined (one row per stream) | — |

> Spotify's `/v1/audio-features` is **deprecated (403)** for new apps, so audio features
> come from **ReccoBeats** (`GET /v1/audio-features?ids=…`, no auth). ReccoBeats returns a
> `content[]` array; each item's Spotify id is parsed out of its `href`, and tracks not in
> ReccoBeats' catalog are simply absent — so **audio coverage < 100% is normal**.

## Prerequisites (one-time)
1. Create a **Spotify developer app** at <https://developer.spotify.com/dashboard> → copy its
   **Client ID** and **Client Secret** (Client-Credentials flow; no user login / redirect needed).
2. Store them in a **Databricks secret scope** (default scope name `spotify`):
   ```powershell
   databricks secrets create-scope spotify
   databricks secrets put-secret spotify client_id     --string-value <CLIENT_ID>
   databricks secrets put-secret spotify client_secret --string-value <CLIENT_SECRET>
   ```
3. Run on **compute with outbound internet** (it calls `api.spotify.com` + `api.reccobeats.com`).
   ⚠️ If your serverless compute blocks egress, run it on a small classic cluster instead.

## How to run
Open `Spotify Dashboard/Enrichment Pipeline` and use the widgets at the top:
1. Leave `mode = test` (enriches `sample_size` = 10 tracks) → run all → check the **Summary** cell
   shows real popularity/genres/audio features. This confirms your credentials + egress work.
2. Set `mode = full` → run all. It enriches everything still missing.

It is **idempotent and resumable**: it only fetches ids not already present, appends per page,
and honors HTTP 429 `Retry-After` with exponential backoff. Re-run it any time after new
listening history to top up — it just fetches the new tracks/artists.

### Batch vs per-id endpoints (Spotify quota)
The batch endpoints (`GET /v1/tracks?ids=`, `/v1/artists?ids=`) require Spotify
**Extended Quota Mode**. Development-mode apps only have the **single-resource**
endpoints (`GET /v1/tracks/{id}`, `/v1/artists/{id}`) and return **403 Forbidden** on
`?ids=`. The pipeline detects this on the first 403 and **transparently falls back to
per-id calls** (it prints a one-line note when it does). Everything still works — it's
just more requests, so a full run is slower (and more 429-throttled). To use the fast
batch path, request Extended Quota Mode on the app (dashboard → app → Settings).

Rough cost: ~23.5k tracks. With batch access ≈ 470 track + a few hundred artist requests
(~10–20 min). On the per-id fallback it's ~1 request per track/artist (~24k+ requests),
so expect longer (often 30–90 min) — but it's resumable, so you can stop and re-run.
Audio features always come from ReccoBeats (~590 requests), unaffected by Spotify quota.

## How the app consumes it
Deep-dive slides query `streams_full` (or the individual tables) read-only as the app's
service principal. That principal already holds **schema-level `SELECT`** on
`spotify_dash.spotify`, so the new tables/view are readable with no extra grant. Until the
pipeline has run, deep-dive slides that need enrichment should treat the columns as nullable
(coverage may be partial) and degrade gracefully.

## Widgets
| Widget | Default | Meaning |
| --- | --- | --- |
| `mode` | `test` | `test` (sample) or `full` |
| `sample_size` | `10` | tracks to enrich in test mode |
| `secret_scope` | `spotify` | Databricks secret scope holding the Spotify creds |
| `client_id_key` / `client_secret_key` | `client_id` / `client_secret` | secret keys |
| `target` | `spotify_dash.spotify` | catalog.schema for outputs |
| `reccobeats_batch` | `40` | ReccoBeats ids per request (lower it if you see 429s) |
