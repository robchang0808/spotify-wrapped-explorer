# Databricks notebook source
BASE_STREAMING = "/Volumes/spotify_dash/spotify_raw/raw_files/streaming"
BASE_ACCOUNT   = "/Volumes/spotify_dash/spotify_raw/raw_files/account"

# COMMAND ----------

# streams_enriched: LEFT JOIN streaming history to library + playlists, flagging is_saved / is_in_playlist.
spark.sql("""
  CREATE OR REPLACE VIEW spotify_dash.spotify.streams_enriched AS
  SELECT 
    s.*,
    CASE WHEN l.spotify_track_uri IS NOT NULL THEN true ELSE false END AS is_saved,
    CASE WHEN p.spotify_track_uri IS NOT NULL THEN true ELSE false END AS is_in_playlist
  FROM spotify_dash.spotify.streaming_history_clean s
  LEFT JOIN spotify_dash.spotify.library_tracks l USING (spotify_track_uri)
  LEFT JOIN (SELECT DISTINCT spotify_track_uri FROM spotify_dash.spotify.playlist_tracks) p 
    USING (spotify_track_uri)
  WHERE s.content_type = 'track'
""")

# COMMAND ----------

# Unique track IDs for Spotify API enrichment (strip the "spotify:track:" prefix).
from pyspark.sql import functions as F
df_unique_tracks = (
    spark.table("spotify_dash.spotify.streaming_history_clean")
    .filter(F.col("spotify_track_uri").isNotNull())
    .select(
        F.col("spotify_track_uri"),
        F.regexp_extract("spotify_track_uri", r"spotify:track:(.+)$", 1).alias("track_id"),
        "track_name", "artist_name"
    )
    .dropDuplicates(["spotify_track_uri"])
)

print(f"Unique tracks to enrich: {df_unique_tracks.count():,}")
# Batch these IDs against the Spotify /audio-features endpoint (100 per call)
# Then join back: df_streams.join(df_features, on="spotify_track_uri")