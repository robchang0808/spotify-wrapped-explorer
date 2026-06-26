# Databricks notebook source
BASE_STREAMING = "/Volumes/spotify_dash/spotify_raw/raw_files/streaming"
BASE_ACCOUNT   = "/Volumes/spotify_dash/spotify_raw/raw_files/account"

from pyspark.sql import functions as F


def _account_file_exists(name):
    """True if an account export file is present. Spotify omits optional files
    (Marquee / Inferences / YourSoundCapsule / SearchQueries) for many accounts, so
    every read below is guarded — a missing file is skipped or written empty rather
    than crashing the whole run."""
    try:
        dbutils.fs.ls(f"{BASE_ACCOUNT}/{name}")
        return True
    except Exception:
        return False

# COMMAND ----------

# Library: array where each record has artist, album, track name, Spotify URI (the "saved" lookup table).
LIBRARY_SCHEMA = "artist string, album string, track_name string, spotify_track_uri string"
if _account_file_exists("YourLibrary.json"):
    df_library = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_ACCOUNT}/YourLibrary.json")
        .select(F.explode("tracks").alias("t"))
        .select(
            F.col("t.artist").alias("artist"),
            F.col("t.album").alias("album"),
            F.col("t.track").alias("track_name"),
            F.col("t.uri").alias("spotify_track_uri")
        )
    )
else:
    print("YourLibrary.json absent — writing empty library_tracks (user has no liked songs)")
    df_library = spark.createDataFrame([], LIBRARY_SCHEMA)

# streams_enriched (Phase 5) LEFT JOINs this table, so it must exist even when empty.
df_library.write.format("delta").mode("overwrite").saveAsTable("spotify_dash.spotify.library_tracks")
print(f"Library tracks: {df_library.count()}")

# COMMAND ----------

# Spotify splits large libraries across Playlist1.json, Playlist2.json, ... — the glob reads ALL of
# them (unions every matching file, mirroring the streaming-file read in Phase 2).
PLAYLIST_SCHEMA = ("playlist_name string, last_modified string, followers int, "
                   "spotify_track_uri string, track_name string, artist_name string, "
                   "album_name string, added_date date")
try:
    df_playlists_raw = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_ACCOUNT}/Playlist*.json")
        .select(F.explode("playlists").alias("pl"))
    )
    df_playlist_tracks = (
        df_playlists_raw
        .select(
            F.col("pl.name").alias("playlist_name"),
            F.col("pl.lastModifiedDate").alias("last_modified"),
            F.col("pl.numberOfFollowers").alias("followers").cast("int"),
            F.explode("pl.items").alias("item")
        )
        .select(
            "playlist_name", "last_modified", "followers",
            F.col("item.track.trackUri").alias("spotify_track_uri"),
            F.col("item.track.trackName").alias("track_name"),
            F.col("item.track.artistName").alias("artist_name"),
            F.col("item.track.albumName").alias("album_name"),
            F.to_date("item.addedDate").alias("added_date")
        )
    )
except Exception as e:
    print(f"No Playlist*.json found ({e}) — writing empty playlist_tracks")
    df_playlist_tracks = spark.createDataFrame([], PLAYLIST_SCHEMA)

# streams_enriched (Phase 5) LEFT JOINs this table, so it must exist even when empty.
df_playlist_tracks.write.format("delta").mode("overwrite").saveAsTable("spotify_dash.spotify.playlist_tracks")
print(f"Playlist track rows: {df_playlist_tracks.count()}")

# COMMAND ----------

# DBTITLE 1,Cell 4
# Search queries: last 90 days per Spotify policy; absent if the user never searched.
SEARCH_SCHEMA = ("search_time timestamp, search_query string, search_platform string, "
                 "query_length int, had_click boolean, searchInteractionURIs array<string>")
if _account_file_exists("SearchQueries.json"):
    df_search = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_ACCOUNT}/SearchQueries.json")
        .withColumn("search_time", F.to_timestamp(F.regexp_replace("searchTime", "\\[UTC\\]", ""))) # strip [UTC]
        .withColumn("query_length", F.length("searchQuery"))
        .withColumn("had_click",
            F.when(F.size("searchInteractionURIs") > 0, True).otherwise(False))
        .select(
            "search_time",
            F.col("searchQuery").alias("search_query"),
            F.col("platform").alias("search_platform"),
            "query_length", "had_click",
            "searchInteractionURIs"
        )
    )
else:
    print("SearchQueries.json absent — writing empty search_queries")
    df_search = spark.createDataFrame([], SEARCH_SCHEMA)

# search_queries_clean view (Phase 4) reads this table, so it must exist even when empty.
df_search.write.format("delta").mode("overwrite").saveAsTable("spotify_dash.spotify.search_queries")

# COMMAND ----------

# DBTITLE 1,Cell 5
# Inferences, marquee, sound capsule — all optional, each skipped if its file is absent.
# No app slide consumes these tables, so a missing file is simply skipped (not written empty).
if _account_file_exists("Inferences.json"):
    df_inferences = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_ACCOUNT}/Inferences.json")
        .select(F.explode("inferences").alias("inference_label"))
        .withColumn("category", F.split("inference_label", "_")[0])
    )
    df_inferences.write.format("delta").mode("overwrite").saveAsTable("spotify_dash.spotify.inferences")
else:
    print("Inferences.json absent — skipping inferences")

if _account_file_exists("Marquee.json"):
    df_marquee = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_ACCOUNT}/Marquee.json")
        .withColumnRenamed("artistName", "artist_name")
        .withColumnRenamed("segment",    "listener_segment")
    )
    df_marquee.write.format("delta").mode("overwrite").saveAsTable("spotify_dash.spotify.marquee_campaigns")
else:
    print("Marquee.json absent — skipping marquee_campaigns")

if _account_file_exists("YourSoundCapsule.json"):
    df_capsule_raw = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_ACCOUNT}/YourSoundCapsule.json")
        .select(F.explode("stats").alias("s"))
    )
    df_capsule = (
        df_capsule_raw.select(
            F.to_date("s.date").alias("date"),
            F.col("s.streamCount").cast("int").alias("stream_count"),
            F.col("s.secondsPlayed").cast("int").alias("seconds_played")
        )
    )
    df_capsule.write.format("delta").mode("overwrite").saveAsTable("spotify_dash.spotify.daily_capsule")
else:
    print("YourSoundCapsule.json absent — skipping daily_capsule")
