# Databricks notebook source
# MAGIC %md
# MAGIC # 🎧 Enrichment Pipeline (for Insights Deep Dive)
# MAGIC
# MAGIC Fetches per-track / per-artist metadata from external APIs and writes Delta tables
# MAGIC that the **Insights Deep Dive** slides build on (genres, mood/audio profile,
# MAGIC popularity, release era, ...).
# MAGIC
# MAGIC **Builds these tables in `spotify_dash.spotify`:**
# MAGIC - `track_metadata`       — popularity, release date/year, duration, explicit, album, primary artist
# MAGIC - `track_artists`        — track_id → artist_id mapping (a track can have several artists)
# MAGIC - `artist_metadata`      — artist popularity, followers
# MAGIC - `artist_genres`        — artist_id → genre (one row per genre)
# MAGIC - `track_audio_features` — energy, danceability, valence, tempo, acousticness, ... (via ReccoBeats)
# MAGIC - `streams_full` (VIEW)  — streams_enriched + all of the above, joined
# MAGIC
# MAGIC **Data sources**
# MAGIC - Spotify Web API `GET /v1/tracks` (≤50 ids/req) and `GET /v1/artists` (≤50 ids/req),
# MAGIC   Client-Credentials auth. (Spotify `/v1/audio-features` is DEPRECATED → 403, not used.)
# MAGIC - ReccoBeats `GET https://api.reccobeats.com/v1/audio-features?ids=...` for audio features
# MAGIC   (no auth; response wrapper is `content`; the Spotify id is parsed out of each item's
# MAGIC   `href`; misses are simply absent; order is NOT preserved).
# MAGIC
# MAGIC **Design**: idempotent + **resumable** (only fetches ids not already enriched, appends per
# MAGIC page), rate-limit aware (honors HTTP 429 `Retry-After`, exponential backoff), and
# MAGIC **test-first** (run `mode=test` on a 10-track sample, verify, then `mode=full`).
# MAGIC
# MAGIC ## Prerequisites (one-time)
# MAGIC 1. Create a **Spotify developer app** (developer.spotify.com) → get its Client ID + Client Secret.
# MAGIC 2. Put them in a **Databricks secret scope** (default scope name `spotify`):
# MAGIC    ```
# MAGIC    databricks secrets create-scope spotify
# MAGIC    databricks secrets put-secret spotify client_id     --string-value <CLIENT_ID>
# MAGIC    databricks secrets put-secret spotify client_secret --string-value <CLIENT_SECRET>
# MAGIC    ```
# MAGIC 3. Run on compute with **outbound internet** (Spotify + ReccoBeats). ReccoBeats needs no key.
# MAGIC
# MAGIC ## How to run
# MAGIC - Set `mode`=**test** → enriches a `sample_size` (10) sample → check the Summary cell, then
# MAGIC   set `mode`=**full** and re-run (resumable — only fetches what's still missing).
# MAGIC - `spotify_meta` controls the **Spotify half** (genres / popularity / release era):
# MAGIC   - **auto** (default): use Spotify's fast **batch** endpoint if the app has it; if not
# MAGIC     (HTTP 403 — no **Extended Quota Mode**), SKIP Spotify metadata. **ReccoBeats audio
# MAGIC     features always run regardless** (batch, no auth) → the sound-profile + energy slides.
# MAGIC   - **per_id**: fetch Spotify metadata one track at a time — works without Extended Quota
# MAGIC     but is SLOW (~1 request/track) and rate-limit/token-expiry prone. Opt-in only.
# MAGIC   - **off**: skip Spotify metadata entirely (ReccoBeats audio features only; no Spotify creds needed).
# MAGIC - To get ALL SIX deep-dive slides on the fast path, request **Extended Quota Mode** for the
# MAGIC   Spotify app (developer dashboard → your app → extend quota); then `auto` uses batch.

# COMMAND ----------

dbutils.widgets.dropdown("mode", "test", ["test", "full"])
# Spotify metadata (genres/popularity/release) needs batch ?ids= access (Extended
# Quota Mode). auto = use batch if available, else SKIP it (ReccoBeats audio still
# runs); per_id = slow one-by-one fallback; off = no Spotify metadata at all.
dbutils.widgets.dropdown("spotify_meta", "auto", ["auto", "per_id", "off"])
dbutils.widgets.text("sample_size", "10", "test sample size")
dbutils.widgets.text("secret_scope", "spotify", "Databricks secret scope")
dbutils.widgets.text("client_id_key", "client_id", "secret key: Spotify client id")
dbutils.widgets.text("client_secret_key", "client_secret", "secret key: Spotify client secret")
dbutils.widgets.text("target", "spotify_dash.spotify", "catalog.schema for outputs")
dbutils.widgets.text("reccobeats_batch", "40", "ReccoBeats ids per request")

MODE = dbutils.widgets.get("mode")
SPOTIFY_META = dbutils.widgets.get("spotify_meta")
SAMPLE_SIZE = int(dbutils.widgets.get("sample_size"))
SCOPE = dbutils.widgets.get("secret_scope")
TARGET = dbutils.widgets.get("target")
RECCO_BATCH = max(1, min(int(dbutils.widgets.get("reccobeats_batch")), 100))
SOURCE_TABLE = f"{TARGET}.streaming_history_clean"

print(f"mode={MODE}  target={TARGET}  reccobeats_batch={RECCO_BATCH}"
      + (f"  sample_size={SAMPLE_SIZE}" if MODE == "test" else ""))

# COMMAND ----------

import base64
import time
from datetime import datetime, timezone

import requests
from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType, LongType, DoubleType, BooleanType, TimestampType,
)

SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API = "https://api.spotify.com/v1"
RECCOBEATS_AUDIO_FEATURES = "https://api.reccobeats.com/v1/audio-features"

SPOTIFY_TRACKS_BATCH = 50   # batch size when ?ids= is available (else per-id fallback)
SPOTIFY_ARTISTS_BATCH = 50
PAGE_TRACKS = 300           # write to Delta this often (finer resumability on long per-id runs)
HTTP_TIMEOUT = 30
MAX_RETRIES = 6             # network / 5xx attempts
RATE_LIMIT_MAX_TRIES = 20   # 429 is recoverable — wait it out on its own generous budget
RATE_LIMIT_MAX_WAIT = 300   # cap a single Retry-After sleep (seconds)

_session = requests.Session()
_now = lambda: datetime.now(timezone.utc)


def _chunk(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _request(method, url, **kw):
    """HTTP with retries. A 429 is recoverable, so we WAIT IT OUT (honoring the
    server's Retry-After) on its own generous budget rather than letting it abort a
    long run; network errors and 5xx use exponential backoff on a separate budget."""
    backoff = 1.0
    err_tries = 0   # network + 5xx
    rl_tries = 0    # 429 (separate, generous budget)
    while True:
        try:
            resp = _session.request(method, url, timeout=HTTP_TIMEOUT, **kw)
        except requests.RequestException:
            err_tries += 1
            if err_tries >= MAX_RETRIES:
                raise
            time.sleep(backoff); backoff = min(backoff * 2, 30); continue
        if resp.status_code == 429:
            rl_tries += 1
            if rl_tries > RATE_LIMIT_MAX_TRIES:
                resp.raise_for_status()  # extraordinarily persistent — surface it
            hdr = resp.headers.get("Retry-After")
            wait = float(hdr) if hdr else min(2 ** rl_tries, 60)
            time.sleep(min(wait, RATE_LIMIT_MAX_WAIT))
            continue  # 429 does NOT consume the network/5xx budget
        if resp.status_code >= 500:
            err_tries += 1
            if err_tries >= MAX_RETRIES:
                resp.raise_for_status()
            time.sleep(backoff); backoff = min(backoff * 2, 30); continue
        return resp


# COMMAND ----------

# MAGIC %md ### Spotify auth (Client Credentials) + helpers

# COMMAND ----------

def _spotify_token():
    id_key, secret_key = dbutils.widgets.get("client_id_key"), dbutils.widgets.get("client_secret_key")
    # .strip() defends against a trailing newline/space accidentally stored in the
    # secret (a common shell quirk) — that would corrupt the Basic-auth credential
    # and make Spotify reject the token request, surfacing later as "No token provided".
    cid = dbutils.secrets.get(SCOPE, id_key).strip()
    secret = dbutils.secrets.get(SCOPE, secret_key).strip()
    if not cid or not secret:
        raise RuntimeError(
            f"Spotify client id/secret came back empty. Check secret scope '{SCOPE}' "
            f"has non-empty keys '{id_key}' and '{secret_key}'.")
    auth = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    resp = _request("POST", SPOTIFY_TOKEN_URL,
                    headers={"Authorization": f"Basic {auth}"},
                    data={"grant_type": "client_credentials"})
    if resp.status_code != 200:
        # Fail with the real reason instead of a downstream 401. A 400/401 here is
        # almost always a wrong/typo'd client id or secret (Spotify: invalid_client).
        raise RuntimeError(
            f"Spotify token request failed: HTTP {resp.status_code}. This is almost "
            f"always a bad client id/secret. Spotify said: {resp.text[:300]}")
    token = resp.json().get("access_token")
    if not token:
        raise RuntimeError(f"Spotify token response had no access_token: {resp.text[:300]}")
    return token


class Spotify:
    def __init__(self):
        # The batch (?ids=) endpoints require Extended Quota Mode; development-mode
        # apps only get the single-resource endpoints (GET /v1/{path}/{id}) and
        # return 403 on ?ids=. Start optimistic, flip off on the first 403.
        self.batch_ok = True
        self._refresh()

    def _refresh(self):
        # Client-Credentials tokens live 3600s. Refresh a bit early so a long
        # (multi-hour) per-id run never sends a request with an expired token.
        self.token = _spotify_token()
        self.token_exp = time.monotonic() + 3300

    def _auth(self):
        if time.monotonic() >= self.token_exp:
            self._refresh()
        return {"Authorization": f"Bearer {self.token}"}

    def _get(self, url, params=None):
        """GET with proactive token refresh near expiry + reactive refresh on 401."""
        resp = None
        for _ in range(3):
            resp = _request("GET", url, headers=self._auth(), params=params or {})
            if resp.status_code == 401:
                self._refresh(); continue   # token rejected/expired — refresh and retry
            return resp
        return resp

    def get_many(self, path, ids, key):
        """Return resource objects for `ids`. Prefers the batch GET /v1/{path}?ids=...
        (50/req); if this app lacks batch access (HTTP 403), transparently falls back
        to per-id GET /v1/{path}/{id}. Unknown/unavailable ids come back as None."""
        if self.batch_ok:
            resp = self._get(f"{SPOTIFY_API}/{path}", {"ids": ",".join(ids)})
            if resp.status_code == 403:
                self.batch_ok = False
                print(f"  note: batch /{path}?ids= is 403 for this app (no extended "
                      f"quota) — falling back to per-id GET /{path}/<id> (slower but works)")
            elif resp.status_code < 400:
                return resp.json().get(key) or []
            else:
                resp.raise_for_status()
        out = []
        for _id in ids:
            r = self._get(f"{SPOTIFY_API}/{path}/{_id}")
            if r.status_code == 404:
                out.append(None); continue
            r.raise_for_status()
            out.append(r.json())
        return out

    def probe_batch(self):
        """Detect batch (?ids=) access once. 200 -> available; 403 -> no Extended
        Quota Mode (single-id endpoints only). Any other status (e.g. 401) surfaces
        so a creds/token problem is reported clearly, not as a downstream error."""
        resp = self._get(f"{SPOTIFY_API}/tracks", {"ids": "11dFghVXANMlKmJXsNCbNl"})
        if resp.status_code == 200:
            self.batch_ok = True
            return True
        if resp.status_code == 403:
            self.batch_ok = False
            return False
        resp.raise_for_status()
        return False


def existing_ids(table, col):
    """The set of ids already enriched (empty if the table doesn't exist yet)."""
    if not spark.catalog.tableExists(table):
        return set()
    return {r[col] for r in spark.table(table).select(col).distinct().collect()}


def append(rows, schema, table, dedup_keys=None):
    if not rows:
        return 0
    df = spark.createDataFrame(rows, schema)
    if dedup_keys:
        df = df.dropDuplicates(dedup_keys)  # belt-and-suspenders within a run
    df.write.format("delta").mode("append").option("mergeSchema", "true").saveAsTable(table)
    return df.count()


def precreate_tables():
    """Create all target tables empty (if absent) so existing_ids(), the LEFT JOINs,
    and the streams_full view are well-defined even on the very first / partial run."""
    spark.sql(f"CREATE TABLE IF NOT EXISTS {TARGET}.track_metadata (spotify_track_uri STRING, track_id STRING, "
              "track_name STRING, popularity INT, duration_ms BIGINT, explicit BOOLEAN, release_date STRING, "
              "release_year INT, album_name STRING, album_type STRING, primary_artist_id STRING, "
              "primary_artist_name STRING, isrc STRING, fetched_at TIMESTAMP) USING DELTA")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {TARGET}.track_artists (track_id STRING, artist_id STRING, "
              "artist_name STRING, position INT) USING DELTA")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {TARGET}.artist_metadata (artist_id STRING, artist_name STRING, "
              "popularity INT, followers BIGINT, fetched_at TIMESTAMP) USING DELTA")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {TARGET}.artist_genres (artist_id STRING, genre STRING, "
              "fetched_at TIMESTAMP) USING DELTA")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {TARGET}.track_audio_features (spotify_track_uri STRING, track_id STRING, "
              "reccobeats_id STRING, isrc STRING, acousticness DOUBLE, danceability DOUBLE, energy DOUBLE, "
              "instrumentalness DOUBLE, `key` INT, liveness DOUBLE, loudness DOUBLE, `mode` INT, "
              "speechiness DOUBLE, tempo DOUBLE, valence DOUBLE, fetched_at TIMESTAMP) USING DELTA")


# COMMAND ----------

# MAGIC %md ### 1) Resolve the track ids to enrich (incremental + test sample)

# COMMAND ----------

precreate_tables()  # ensure all target tables exist before any read/join/view

all_ids = [r["id"] for r in spark.sql(f"""
    SELECT DISTINCT regexp_replace(spotify_track_uri, '^spotify:track:', '') AS id
    FROM {SOURCE_TABLE}
    WHERE content_type = 'track' AND spotify_track_uri LIKE 'spotify:track:%'
""").collect()]

TBL_TRACKS = f"{TARGET}.track_metadata"
TBL_TRACK_ARTISTS = f"{TARGET}.track_artists"
TBL_ARTISTS = f"{TARGET}.artist_metadata"
TBL_GENRES = f"{TARGET}.artist_genres"
TBL_FEATURES = f"{TARGET}.track_audio_features"

todo_tracks = sorted(set(all_ids) - existing_ids(TBL_TRACKS, "track_id"))
if MODE == "test":
    todo_tracks = todo_tracks[:SAMPLE_SIZE]
print(f"{len(all_ids)} distinct tracks total · {len(todo_tracks)} to fetch this run")

# Decide ONCE whether to fetch Spotify metadata this run (sections 2 & 3). The batch
# ?ids= endpoint needs Extended Quota Mode; without it only slow per-id calls work.
# ReccoBeats audio features (section 4) ALWAYS run regardless — they need no Spotify.
run_meta = False
sp = None
if SPOTIFY_META == "off":
    print("Spotify metadata OFF — running ReccoBeats audio features only (no Spotify creds needed).")
else:
    sp = Spotify()  # fetches a token; raises clearly if creds/scope are wrong
    if sp.probe_batch():
        run_meta = True
        print("Spotify batch access OK — fetching metadata via the fast batch endpoint.")
    elif SPOTIFY_META == "per_id":
        run_meta = True
        print("Spotify batch is 403 (no Extended Quota) — per_id mode: fetching ONE-BY-ONE (SLOW).")
    else:  # auto + no batch access -> skip Spotify metadata, keep the run light + reliable
        print("Spotify metadata SKIPPED — this app has no batch (Extended Quota) access.\n"
              "  → ReccoBeats audio features still run (your_sound_profile + energy_by_time_of_day).\n"
              "  → For genres / music age / mainstream / ahead-of-the-curve: request Extended Quota\n"
              "    Mode for the Spotify app, or re-run with spotify_meta=per_id (slow, ~1 req/track).")

# COMMAND ----------

# MAGIC %md ### 2) Spotify track metadata → track_metadata + track_artists

# COMMAND ----------

TRACK_SCHEMA = StructType([
    StructField("spotify_track_uri", StringType()), StructField("track_id", StringType()),
    StructField("track_name", StringType()), StructField("popularity", IntegerType()),
    StructField("duration_ms", LongType()), StructField("explicit", BooleanType()),
    StructField("release_date", StringType()), StructField("release_year", IntegerType()),
    StructField("album_name", StringType()), StructField("album_type", StringType()),
    StructField("primary_artist_id", StringType()), StructField("primary_artist_name", StringType()),
    StructField("isrc", StringType()), StructField("fetched_at", TimestampType()),
])
TRACK_ARTIST_SCHEMA = StructType([
    StructField("track_id", StringType()), StructField("artist_id", StringType()),
    StructField("artist_name", StringType()), StructField("position", IntegerType()),
])


def _release_year(date_str):
    if date_str and len(date_str) >= 4 and date_str[:4].isdigit():
        return int(date_str[:4])
    return None


if todo_tracks and run_meta:
    written = 0
    page_tracks, page_links = [], []
    for batch in _chunk(todo_tracks, SPOTIFY_TRACKS_BATCH):
        ts = _now()
        for t in sp.get_many("tracks", batch, "tracks"):
            if not t:  # unknown / unavailable id
                continue
            artists = t.get("artists") or [{}]
            page_tracks.append({
                "spotify_track_uri": f"spotify:track:{t['id']}", "track_id": t["id"],
                "track_name": t.get("name"), "popularity": t.get("popularity"),
                "duration_ms": t.get("duration_ms"), "explicit": t.get("explicit"),
                "release_date": (t.get("album") or {}).get("release_date"),
                "release_year": _release_year((t.get("album") or {}).get("release_date")),
                "album_name": (t.get("album") or {}).get("name"),
                "album_type": (t.get("album") or {}).get("album_type"),
                "primary_artist_id": artists[0].get("id"), "primary_artist_name": artists[0].get("name"),
                "isrc": (t.get("external_ids") or {}).get("isrc"), "fetched_at": ts,
            })
            for pos, a in enumerate(artists):
                if a.get("id"):
                    page_links.append({"track_id": t["id"], "artist_id": a["id"],
                                       "artist_name": a.get("name"), "position": pos})
        if len(page_tracks) >= PAGE_TRACKS:
            # write track_artists first so a track in track_metadata always has its links
            append(page_links, TRACK_ARTIST_SCHEMA, TBL_TRACK_ARTISTS, ["track_id", "artist_id"])
            written += append(page_tracks, TRACK_SCHEMA, TBL_TRACKS, ["track_id"])
            page_tracks, page_links = [], []
            print(f"  ...{written} tracks written")
    append(page_links, TRACK_ARTIST_SCHEMA, TBL_TRACK_ARTISTS, ["track_id", "artist_id"])
    written += append(page_tracks, TRACK_SCHEMA, TBL_TRACKS, ["track_id"])
    print(f"track_metadata: wrote {written} tracks")
else:
    print("track_metadata: skipped (no new tracks, or Spotify metadata not run this run)")

# COMMAND ----------

# MAGIC %md ### 3) Spotify artist metadata + genres → artist_metadata + artist_genres

# COMMAND ----------

ARTIST_SCHEMA = StructType([
    StructField("artist_id", StringType()), StructField("artist_name", StringType()),
    StructField("popularity", IntegerType()), StructField("followers", LongType()),
    StructField("fetched_at", TimestampType()),
])
GENRE_SCHEMA = StructType([
    StructField("artist_id", StringType()), StructField("genre", StringType()),
    StructField("fetched_at", TimestampType()),
])

todo_artists = []
if spark.catalog.tableExists(TBL_TRACK_ARTISTS):
    todo_artists = sorted({r["artist_id"] for r in spark.sql(f"""
        SELECT DISTINCT artist_id FROM {TBL_TRACK_ARTISTS} WHERE artist_id IS NOT NULL
    """).collect()} - existing_ids(TBL_ARTISTS, "artist_id"))

if todo_artists and run_meta:
    a_rows, g_rows = [], []
    for batch in _chunk(todo_artists, SPOTIFY_ARTISTS_BATCH):
        ts = _now()
        for a in sp.get_many("artists", batch, "artists"):
            if not a:
                continue
            a_rows.append({"artist_id": a["id"], "artist_name": a.get("name"),
                           "popularity": a.get("popularity"),
                           "followers": (a.get("followers") or {}).get("total"), "fetched_at": ts})
            for g in (a.get("genres") or []):
                g_rows.append({"artist_id": a["id"], "genre": g, "fetched_at": ts})
    append(g_rows, GENRE_SCHEMA, TBL_GENRES, ["artist_id", "genre"])
    print(f"artist_metadata: wrote {append(a_rows, ARTIST_SCHEMA, TBL_ARTISTS, ['artist_id'])} artists, {len(g_rows)} genre rows")
else:
    print("artist_metadata: skipped (no new artists, or Spotify metadata not run this run)")

# COMMAND ----------

# MAGIC %md ### 4) ReccoBeats audio features → track_audio_features
# MAGIC Map each `content[]` item back to its Spotify id via `href`; misses are simply absent.

# COMMAND ----------

FEATURE_SCHEMA = StructType([
    StructField("spotify_track_uri", StringType()), StructField("track_id", StringType()),
    StructField("reccobeats_id", StringType()), StructField("isrc", StringType()),
    StructField("acousticness", DoubleType()), StructField("danceability", DoubleType()),
    StructField("energy", DoubleType()), StructField("instrumentalness", DoubleType()),
    StructField("key", IntegerType()), StructField("liveness", DoubleType()),
    StructField("loudness", DoubleType()), StructField("mode", IntegerType()),
    StructField("speechiness", DoubleType()), StructField("tempo", DoubleType()),
    StructField("valence", DoubleType()), StructField("fetched_at", TimestampType()),
])


def _spotify_id_from_href(href):
    # "https://open.spotify.com/track/<ID>" -> "<ID>"
    if href and "/track/" in href:
        return href.rstrip("/").split("/track/")[-1].split("?")[0]
    return None


todo_features = sorted(set(all_ids) - existing_ids(TBL_FEATURES, "track_id"))
if MODE == "test":
    todo_features = todo_features[:SAMPLE_SIZE]  # bounded but still resumable (retries past misses)

if todo_features:
    rows, processed = [], 0
    for batch in _chunk(todo_features, RECCO_BATCH):
        resp = _request("GET", RECCOBEATS_AUDIO_FEATURES, params={"ids": ",".join(batch)})
        processed += len(batch)
        if resp.status_code == 404:
            continue  # none of this batch is in ReccoBeats' catalog
        resp.raise_for_status()
        ts = _now()
        for it in (resp.json().get("content") or []):
            sid = _spotify_id_from_href(it.get("href"))
            if not sid:
                continue
            rows.append({
                "spotify_track_uri": f"spotify:track:{sid}", "track_id": sid,
                "reccobeats_id": it.get("id"), "isrc": it.get("isrc"),
                "acousticness": it.get("acousticness"), "danceability": it.get("danceability"),
                "energy": it.get("energy"), "instrumentalness": it.get("instrumentalness"),
                "key": it.get("key"), "liveness": it.get("liveness"),
                "loudness": it.get("loudness"), "mode": it.get("mode"),
                "speechiness": it.get("speechiness"), "tempo": it.get("tempo"),
                "valence": it.get("valence"), "fetched_at": ts,
            })
        time.sleep(0.3)  # be polite; backoff handles 429
        if len(rows) >= PAGE_TRACKS:
            append(rows, FEATURE_SCHEMA, TBL_FEATURES, ["track_id"]); print(f"  ...{processed}/{len(todo_features)} probed")
            rows = []
    wrote = append(rows, FEATURE_SCHEMA, TBL_FEATURES, ["track_id"])
    print(f"track_audio_features: probed {processed}, wrote final {wrote} (coverage < 100% is normal)")
else:
    print("track_audio_features: nothing new to fetch")

# COMMAND ----------

# MAGIC %md ### 5) streams_full — everything joined (one row per stream)

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW {TARGET}.streams_full AS
SELECT
  se.*,
  tm.track_name        AS meta_track_name,
  tm.popularity        AS track_popularity,
  tm.release_date,
  tm.release_year,
  tm.duration_ms       AS track_duration_ms,
  tm.explicit,
  tm.album_type,
  tm.primary_artist_id,
  af.acousticness, af.danceability, af.energy, af.instrumentalness, af.key,
  af.liveness, af.loudness, af.mode, af.speechiness, af.tempo, af.valence,
  am.popularity        AS artist_popularity,
  am.followers         AS artist_followers,
  g.genres             AS artist_genres
FROM {TARGET}.streams_enriched se
LEFT JOIN {TARGET}.track_metadata        tm USING (spotify_track_uri)
LEFT JOIN {TARGET}.track_audio_features  af USING (spotify_track_uri)
LEFT JOIN {TARGET}.artist_metadata       am ON tm.primary_artist_id = am.artist_id
LEFT JOIN (SELECT artist_id, collect_set(genre) AS genres FROM {TARGET}.artist_genres GROUP BY artist_id) g
       ON tm.primary_artist_id = g.artist_id
""")
print(f"created view {TARGET}.streams_full")

# COMMAND ----------

# MAGIC %md ### Summary / coverage

# COMMAND ----------

def _count(tbl):
    return spark.table(tbl).count() if spark.catalog.tableExists(tbl) else 0

total_tracks = len(all_ids)
_cov = (_count(TBL_FEATURES) / total_tracks * 100) if total_tracks else 0.0
print(f"distinct tracks in history : {total_tracks}")
print(f"track_metadata rows        : {_count(TBL_TRACKS)}")
print(f"track_audio_features rows  : {_count(TBL_FEATURES)}  ({_cov:.1f}% audio coverage)")
print(f"artist_metadata rows       : {_count(TBL_ARTISTS)}")
print(f"artist_genres rows         : {_count(TBL_GENRES)}")
print("\nSample of streams_full (enriched columns):")
spark.sql(f"""
  SELECT track_name, artist_name, track_popularity, release_year, energy, danceability, valence, artist_genres
  FROM {TARGET}.streams_full
  WHERE energy IS NOT NULL
  LIMIT 10
""").show(truncate=40)
