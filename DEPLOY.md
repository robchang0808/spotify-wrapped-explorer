# Deploying the Spotify Wrapped Explorer

The app lives in [`app/`](app/) and deploys via the Databricks Asset Bundle in
[`databricks.yml`](databricks.yml). It runs as its **own service principal** and
reads the warehouse id from an attached resource — no personal access token.

> **⚠️ The one manual step you cannot skip:** after the first deploy you MUST grant
> the app's service principal `SELECT` on `spotify_dash.spotify`. The warehouse
> `CAN_USE` resource only grants *compute* access — it grants nothing in Unity
> Catalog. Without the grant the app deploys and starts fine but every query
> returns `PERMISSION_DENIED` and the user sees an error on the first screen.
> The service principal does not exist until the first deploy, so this is
> necessarily a post-deploy step (it cannot be put in the bundle).

## Runbook

```powershell
# 0. (once) sanity check the bundle
databricks bundle validate -t dev

# 1. Deploy: uploads app/ source and creates the app + its service principal.
databricks bundle deploy -t dev

# 2. Find the app's service principal application id.
databricks apps get spotify-wrapped-explorer
#    -> note "service_principal_client_id" (a UUID). Call it <SP_APP_ID> below.
#    -> also note "url" (the app URL) for step 5.
```

```sql
-- 3. Grant the SP read access on the data (run as a catalog/schema admin).
--    Schema-level SELECT covers all current AND future tables/views the app uses.
GRANT USE CATALOG ON CATALOG spotify_dash       TO `<SP_APP_ID>`;
GRANT USE SCHEMA  ON SCHEMA  spotify_dash.spotify TO `<SP_APP_ID>`;
GRANT SELECT      ON SCHEMA  spotify_dash.spotify TO `<SP_APP_ID>`;
```

Run that SQL on the warehouse, e.g. via the statement API:
```powershell
$sp = "<SP_APP_ID>"
$wh = "45e6e531f84efbd1"
@"
GRANT USE CATALOG ON CATALOG spotify_dash TO `$sp`;
"@ # ...repeat per statement, or paste all three in a SQL editor cell.
databricks api post /api/2.0/sql/statements --json (@{warehouse_id=$wh; statement="GRANT SELECT ON SCHEMA spotify_dash.spotify TO ``$sp``"; wait_timeout="30s"} | ConvertTo-Json)
```
(The grant must be issued by a principal that owns/administers `spotify_dash` —
i.e. your Databricks catalog-admin / workspace account.)

```powershell
# 4. Start / (re)deploy the app code.
databricks bundle run spotify_wrapped

# 5. Open the app URL from step 2 in a browser. You should land on the window picker.
```

## Redeploys

After the first-time grant, day-to-day changes are just:
```powershell
databricks bundle deploy -t dev
databricks bundle run spotify_wrapped
```
The grant persists (it's on the SP, which is stable across redeploys).

## Load a different listener's data

The pipeline holds **one listener's data at a time** (every ingestion write is
`mode("overwrite")`; no `user_id` column), and it already accepts any standard-format
Spotify export with **no code changes**. One listener at a time, exactly as set up.

> **It's two *folders* of JSON files, not "two files."** They live in one Unity Catalog
> volume — catalog **`spotify_dash`** ▸ schema **`spotify_raw`** ▸ volume **`raw_files`** —
> split into `…/raw_files/streaming/` (play history) and `…/raw_files/account/` (library,
> playlists, searches). The ingestion **reads every matching file in each folder and
> unions them**, so you must **delete the previous listener's files first** — uploading new
> files doesn't remove the old ones (Spotify names them differently per person), and
> leftovers would merge two people's data.

**1 · Clear both folders.** Catalog Explorer → **spotify_dash** → **spotify_raw** → volume
**raw_files** → open **`streaming/`**, select all files → Delete; repeat for **`account/`**.
(Delete the *files*, keep the folders.) The CLI `databricks fs rm -r` against the volume
path works too.

**2 · Upload the new export.** Get it from Spotify (**Account ▸ Privacy ▸ Download your
data ▸ Extended streaming history + Account data**; the extended-history email can take a
few days). Unzip, then upload each file to the matching folder (open the folder → **Upload
to this volume**):

| Folder | Files | Required? |
| --- | --- | --- |
| `raw_files/streaming/` | `Streaming_History_Audio_*.json` (one or more) | **required** |
| `raw_files/streaming/` | `Streaming_History_Video_*.json` | optional |
| `raw_files/account/` | `YourLibrary.json` | optional — liked songs |
| `raw_files/account/` | `Playlist1.json`, `Playlist2.json`, … | optional — playlists |
| `raw_files/account/` | `SearchQueries.json` | optional — "Did You Click?" slide |
| `raw_files/account/` | `Inferences.json`, `Marquee.json`, `YourSoundCapsule.json` | optional — not shown in any slide |

Any optional file that's absent is handled automatically (its table is written empty or
skipped — nothing crashes). The streaming and `Playlist*` files are read by wildcard, so a
different number of numbered files is fine.

**3 · Re-run the ingestion notebooks, in order: Phase 1 → 2 → 3 → 4 → 5.**
1. **Phase 1 — Data Upload** — lists both folders (confirm the upload) and creates the schema.
2. **Phase 2 — Streaming Ingestion** → `streaming_history` (+ `video_history` if present).
3. **Phase 3 — Account Ingestion** → `library_tracks`, `playlist_tracks`, `search_queries` (+ optional aux).
4. **Phase 4 — Data Cleaning** → `streaming_history_clean` (+ `music_streams` / `podcast_streams` / `search_queries_clean`).
5. **Phase 5 — Join Tables** → `streams_enriched`.
   Each notebook **overwrites** its tables, so this cleanly replaces the previous listener.
   (Source mirrored in [`_workspace_export/`](_workspace_export/) as `PhaseN_*.py`.)

**4 · Set the listener's locale** in [`app/app.yaml`](app/app.yaml): `WRAPPED_LOCAL_TZ`
(their IANA zone, e.g. `Europe/Madrid`) and `WRAPPED_HEMISPHERE` (`north`/`south`). A wrong
zone shifts the heatmap/"prime time"; a wrong hemisphere flips the seasons.

**5 · Redeploy + restart** — `databricks bundle deploy -t dev && databricks bundle run
spotify_wrapped -t dev`. The restart is **required**: the app memoizes the data's date
range and built journeys for the life of the process, so without it the app keeps serving
the *previous* listener's insights.

**6 · (recommended) Re-run the Enrichment Pipeline** so the new listener's tracks get
audio features — the Insights Deep Dive audio slides hide until then. The catalog is keyed
by track and universal (safe to share across listeners); it's idempotent/resumable. See
[`app/backend/slides/insights_deep_dive/enrichment/`](app/backend/slides/insights_deep_dive/enrichment/).

> This serves **one listener per deployment**. Serving multiple listeners at once
> (a `user_id` column threaded through every query + an in-app selector, or a
> per-listener catalog/schema) is a larger architectural change — not yet built.

## Verifying

- `GET <url>/healthz` → `{"status":"ok"}` (app is up).
- `GET <url>/api/meta` → date range + windows (warehouse + UC grant both working).
- The picker → pick a window → the story deck plays.

If `/api/meta` returns 503 with a permission error, the UC grant (step 3) is
missing or the warehouse is unreachable.
