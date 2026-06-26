# Databricks notebook source
BASE_STREAMING = "/Volumes/spotify_dash/spotify_raw/raw_files/streaming"
BASE_ACCOUNT   = "/Volumes/spotify_dash/spotify_raw/raw_files/account"

# COMMAND ----------

# Drop exact duplicate plays, keyed on timestamp + track + ms_played + platform.
from pyspark.sql import functions as F
df_audio = spark.table("spotify_dash.spotify.streaming_history")
df_deduped = df_audio.dropDuplicates([
    "ts", "spotify_track_uri", "ms_played", "platform"
])

removed = df_audio.count() - df_deduped.count()
print(f"Removed {removed} duplicate rows")

# Classify each play by engagement level (the engagement_tier convention used across all slides).
df_enriched = df_deduped.withColumn("engagement_tier",
    F.when(F.col("ms_played") == 0,                F.lit("ghost"))       # 0ms: likely a loading error
     .when(F.col("ms_played") < 5_000,             F.lit("accidental"))  # <5s: accidental
     .when(F.col("ms_played") < 30_000,            F.lit("skip"))        # 5–30s: skip
     .when(F.col("ms_played") < 120_000,           F.lit("partial"))     # 30s–2min: partial listen
     .otherwise(                                    F.lit("full"))       # 2min+: intentional listening
)

df_enriched.groupBy("engagement_tier").count().orderBy("count", ascending=False).show()

# COMMAND ----------

# Normalize platform strings into a device label — the raw values mix full names and shorthand.
df_enriched = df_enriched.withColumn("device",
    F.when(
        F.lower(F.col("platform")).rlike("^ios|iphone"),    F.lit("iPhone")
    ).when(
        F.lower(F.col("platform")).rlike("os x|^osx|mac"),  F.lit("Mac")
    ).when(
        F.lower(F.col("platform")).rlike("android"),         F.lit("Android")
    ).when(
        F.lower(F.col("platform")).rlike("windows|win32"),   F.lit("Windows")
    ).when(
        F.col("platform") == "not_applicable",               F.lit("Unknown")
    ).otherwise(F.lit("Other"))
)

# Also extract iOS model year where possible
df_enriched = df_enriched.withColumn("ios_model",
    F.when(
        F.regexp_extract("platform", r"iPhone(\d+),", 1) != "",
        F.regexp_extract("platform", r"iPhone(\d+),", 1).cast("int")
    ).otherwise(None)  # NULL for non-iPhone platforms
)

# COMMAND ----------

# Dedicated views so callers can query tracks and podcasts directly.
spark.sql("""
CREATE OR REPLACE VIEW spotify_dash.spotify.music_streams AS
SELECT * FROM spotify_dash.spotify.streaming_history
WHERE content_type = 'track'
  AND track_name IS NOT NULL
  AND artist_name IS NOT NULL
""")

spark.sql("""
CREATE OR REPLACE VIEW spotify_dash.spotify.podcast_streams AS
SELECT * FROM spotify_dash.spotify.streaming_history
WHERE content_type = 'podcast'
  AND episode_name IS NOT NULL
""")

# COMMAND ----------

# Map raw start/end reason codes to readable behavioral categories.
df_enriched = (
    df_enriched
    .withColumn("start_reason_clean",
        F.when(F.col("reason_start") == "trackdone",  F.lit("autoplay"))
         .when(F.col("reason_start") == "fwdbtn",     F.lit("user_skip_fwd"))
         .when(F.col("reason_start") == "clickrow",   F.lit("manual_select"))
         .when(F.col("reason_start") == "playbtn",    F.lit("play_button"))
         .when(F.col("reason_start") == "backbtn",    F.lit("user_skip_back"))
         .when(F.col("reason_start") == "appload",    F.lit("app_resume"))
         .when(F.col("reason_start") == "remote",     F.lit("remote_device"))
         .otherwise(F.col("reason_start"))
    )
    .withColumn("end_reason_clean",
        F.when(F.col("reason_end") == "trackdone",    F.lit("completed"))
         .when(F.col("reason_end") == "fwdbtn",       F.lit("skipped_fwd"))
         .when(F.col("reason_end") == "endplay",      F.lit("session_end"))
         .when(F.col("reason_end") == "logout",       F.lit("logout"))
         .when(F.col("reason_end") == "backbtn",      F.lit("skipped_back"))
         .when(F.col("reason_end") == "remote",       F.lit("remote_device"))
         .when(F.col("reason_end") == "unexpected-exit-while-paused", F.lit("app_crash_paused"))
         .when(F.col("reason_end") == "trackerror",   F.lit("track_error"))
         .otherwise(F.col("reason_end"))
    )
)

# COMMAND ----------

# Clean search queries: flag 1-2 char partial keystrokes and normalize the platform field.
spark.sql("""
  CREATE OR REPLACE VIEW spotify_dash.spotify.search_queries_clean AS
  SELECT *,
    CASE WHEN LENGTH(TRIM(search_query)) <= 2 THEN true ELSE false END AS is_partial,
    CASE WHEN search_platform = '' THEN 'unknown' ELSE LOWER(search_platform) END AS platform_clean
  FROM spotify_dash.spotify.search_queries
""")

# COMMAND ----------

df_enriched.write \
    .format("delta") \
    .partitionBy("year") \
    .mode("overwrite") \
    .option("overwriteSchema", "true") \
    .saveAsTable("spotify_dash.spotify.streaming_history_clean")

# Run OPTIMIZE + ZORDER for fast artist/track queries
spark.sql("""
  OPTIMIZE spotify_dash.spotify.streaming_history_clean 
  ZORDER BY (artist_name, track_name)
""")

print("All tables ready:")