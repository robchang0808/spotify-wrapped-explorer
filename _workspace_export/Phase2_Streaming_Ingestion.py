# Databricks notebook source
BASE_STREAMING = "/Volumes/spotify_dash/spotify_raw/raw_files/streaming"
BASE_ACCOUNT   = "/Volumes/spotify_dash/spotify_raw/raw_files/account"

# COMMAND ----------

# MAGIC %md
# MAGIC ### Audio Files

# COMMAND ----------

# Glob unions every Streaming_History_Audio_*.json automatically.
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import *

df_audio_raw = (
    spark.read
    .option("multiline", "true")
    .json(f"{BASE_STREAMING}/Streaming_History_Audio_*.json")
)

print(f"Rows: {df_audio_raw.count():,}")  # expect ~243,326
df_audio_raw.printSchema()
df_audio_raw.show(3, truncate=False)

# COMMAND ----------

# JSON infers everything as strings: rename to clean names and cast timestamp/numeric/boolean fields.
df_audio = (
    df_audio_raw
    .withColumnRenamed("master_metadata_track_name",         "track_name")
    .withColumnRenamed("master_metadata_album_artist_name",  "artist_name")
    .withColumnRenamed("master_metadata_album_album_name",   "album_name")
    .withColumn("ts",        F.to_timestamp("ts"))             # ISO 8601 UTC
    .withColumn("ms_played", F.col("ms_played").cast("long"))
    .withColumn("shuffle",   F.col("shuffle").cast("boolean"))
    .withColumn("skipped",   F.col("skipped").cast("boolean"))
    .withColumn("offline",   F.col("offline").cast("boolean"))
    .withColumn("incognito_mode", F.col("incognito_mode").cast("boolean"))
    # Derive time features upfront — used in nearly every analysis
    .withColumn("year",       F.year("ts"))
    .withColumn("month",      F.month("ts"))
    .withColumn("hour",       F.hour("ts"))
    .withColumn("day_of_week",F.dayofweek("ts"))   # 1=Sun, 7=Sat
    .withColumn("date",       F.to_date("ts"))
    # Content type flag (song vs podcast vs audiobook)
    .withColumn("content_type", 
        F.when(F.col("episode_name").isNotNull(),   F.lit("podcast"))
         .when(F.col("audiobook_title").isNotNull(),F.lit("audiobook"))
         .otherwise(F.lit("track")))
    # Minutes played (more human-readable than ms)
    .withColumn("minutes_played", F.round(F.col("ms_played") / 60000.0, 3))
)

df_audio.printSchema()

# COMMAND ----------

# DBTITLE 1,Cell 5
# Partition by year: analyses filter by year, so this improves query efficiency.
df_audio.write \
    .format("delta") \
    .partitionBy("year") \
    .mode("overwrite") \
    .saveAsTable("spotify_dash.spotify.streaming_history")

spark.sql("DESCRIBE DETAIL spotify_dash.spotify.streaming_history").show(truncate=False)
spark.sql("SELECT year, count(*) as plays FROM spotify_dash.spotify.streaming_history GROUP BY year ORDER BY year").show()

# COMMAND ----------

# MAGIC %md
# MAGIC ### Video Files

# COMMAND ----------

# Video files (same schema as audio) are optional — guard the read so an absent glob doesn't abort the run.
try:
    df_video = (
        spark.read
        .option("multiline", "true")
        .json(f"{BASE_STREAMING}/Streaming_History_Video_*.json")
        .withColumn("ts",         F.to_timestamp("ts"))
        .withColumn("ms_played",  F.col("ms_played").cast("long"))
        .withColumn("minutes_played", F.round(F.col("ms_played") / 60000.0, 3))
        .withColumn("year",       F.year("ts"))
        .withColumn("content_type",
            F.when(F.col("episode_name").isNotNull(), F.lit("podcast_video"))
             .otherwise(F.lit("music_video")))
    )
    df_video.write \
        .format("delta") \
        .mode("overwrite") \
        .saveAsTable("spotify_dash.spotify.video_history")
except Exception as e:
    print(f"No Streaming_History_Video_*.json ({e}) — skipping video_history")