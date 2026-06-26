# Databricks notebook source
# MAGIC %md
# MAGIC
# MAGIC # Spotify Databricks Table Reference
# MAGIC
# MAGIC **Catalog:** `spotify_dash`  
# MAGIC **All tables live under:** `spotify_dash.spotify.<table_name>`  
# MAGIC **Last updated:** June 2026
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `streaming_history_clean`
# MAGIC
# MAGIC The core dataset: every play event from Nov 2019 – May 2026  
# MAGIC ~243,326 rows, partitioned by year.  
# MAGIC **One row = one play event.**  
# MAGIC Use the view [`music_streams`](#view-music_streams) for music-only analysis.
# MAGIC
# MAGIC | Column                  | Type        | Description                                                                                   |
# MAGIC |-------------------------|-------------|-----------------------------------------------------------------------------------------------|
# MAGIC | ts                      | timestamp   | UTC timestamp when the track ended (e.g. `2024-01-16T00:27:49Z`)                              |
# MAGIC | platform                | string      | Raw device string (use `device` instead)                                                      |
# MAGIC | device                  | string      | Cleaned device category (e.g. iPhone, Mac, Android, Windows, Unknown, Other)                  |
# MAGIC | ms_played               | long        | Milliseconds played (divide by 60000 for minutes, 3600000 for hours)                          |
# MAGIC | minutes_played          | double      | Pre-calculated: ms_played / 60000                                                             |
# MAGIC | conn_country            | string      | Country code at time of play (e.g. US, JP, TW)                                                |
# MAGIC | ip_addr                 | string      | IP address at time of play (personal data)                                                    |
# MAGIC | track_name              | string      | Song title (null for podcasts/audiobooks)                                                     |
# MAGIC | artist_name             | string      | Artist name (null for podcasts/audiobooks)                                                    |
# MAGIC | album_name              | string      | Album name (null for podcasts/audiobooks)                                                     |
# MAGIC | spotify_track_uri       | string      | Unique Spotify track ID (for joins)                                                           |
# MAGIC | episode_name            | string      | Podcast episode title (null for music)                                                        |
# MAGIC | episode_show_name       | string      | Podcast show name (null for music)                                                            |
# MAGIC | spotify_episode_uri     | string      | Spotify URI for podcast episode (null for music)                                              |
# MAGIC | audiobook_title         | string      | Audiobook title (null for music/podcast)                                                      |
# MAGIC | audiobook_uri           | string      | Spotify URI for audiobook (null for music/podcast)                                            |
# MAGIC | audiobook_chapter_uri   | string      | URI for specific chapter played                                                               |
# MAGIC | audiobook_chapter_title | string      | Title of specific chapter played                                                              |
# MAGIC | reason_start            | string      | Raw reason track started (e.g. trackdone, fwdbtn, clickrow, playbtn, etc.)                    |
# MAGIC | reason_end              | string      | Raw reason track stopped (e.g. trackdone, fwdbtn, endplay, logout, etc.)                      |
# MAGIC | start_reason_clean      | string      | Human-readable reason started (e.g. autoplay, manual_select, play_button, etc.)               |
# MAGIC | end_reason_clean        | string      | Human-readable reason ended (e.g. completed, skipped_fwd, session_end, etc.)                  |
# MAGIC | shuffle                 | boolean     | True if shuffle was on                                                                        |
# MAGIC | skipped                 | boolean     | True if Spotify classified as skip (can be null in older records)                             |
# MAGIC | offline                 | boolean     | True if played offline                                                                        |
# MAGIC | offline_timestamp       | long        | Unix timestamp when offline play was cached                                                   |
# MAGIC | incognito_mode          | boolean     | True if played in private session                                                             |
# MAGIC | content_type            | string      | Content type: track, podcast, audiobook                                                       |
# MAGIC | engagement_tier         | string      | Listening depth: ghost, accidental, skip, partial, full                                       |
# MAGIC | year                    | int         | Year (partition/filter)                                                                       |
# MAGIC | month                   | int         | Month (1–12)                                                                                  |
# MAGIC | hour                    | int         | Hour (0–23 UTC)                                                                               |
# MAGIC | day_of_week             | int         | Day of week (1=Sun, 7=Sat)                                                                    |
# MAGIC | date                    | date        | Calendar date                                                                                 |
# MAGIC | ios_model               | int         | iPhone model number (from platform string)                                                    |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## View: `music_streams`
# MAGIC
# MAGIC Filtered view of `streaming_history_clean` — **music tracks only**.  
# MAGIC Excludes podcasts and audiobooks.  
# MAGIC **Use for most music analysis.**  
# MAGIC _Same columns as `streaming_history_clean`._
# MAGIC
# MAGIC **Filter:**  
# MAGIC `WHERE content_type = 'track' AND track_name IS NOT NULL AND artist_name IS NOT NULL`
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## View: `streams_enriched`
# MAGIC
# MAGIC `music_streams` + two extra boolean columns from joining library and playlists.  
# MAGIC **Use to compare saved vs unsaved listening behavior.**
# MAGIC
# MAGIC | Extra Column      | Type    | Description                                         |
# MAGIC |-------------------|---------|-----------------------------------------------------|
# MAGIC | is_saved          | boolean | True if track is in your liked songs (`library_tracks`) |
# MAGIC | is_in_playlist    | boolean | True if track appears in any of your playlists      |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `library_tracks`
# MAGIC
# MAGIC Your 980 liked/saved songs (static snapshot).  
# MAGIC Join to `streaming_history_clean` on `spotify_track_uri` to flag plays of liked songs.
# MAGIC
# MAGIC | Column            | Type    | Description                |
# MAGIC |-------------------|---------|----------------------------|
# MAGIC | artist            | string  | Artist name                |
# MAGIC | album             | string  | Album name                 |
# MAGIC | track_name        | string  | Track title                |
# MAGIC | spotify_track_uri | string  | Spotify URI (join key)     |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `playlist_tracks`
# MAGIC
# MAGIC All tracks across your 19 playlists (one row per track per playlist).  
# MAGIC 1,642 total rows. Join to `streaming_history_clean` on `spotify_track_uri`.
# MAGIC
# MAGIC | Column            | Type    | Description                |
# MAGIC |-------------------|---------|----------------------------|
# MAGIC | playlist_name     | string  | Playlist name              |
# MAGIC | last_modified     | string  | Date playlist last changed |
# MAGIC | followers         | int     | Playlist followers         |
# MAGIC | spotify_track_uri | string  | Spotify URI (join key)     |
# MAGIC | track_name        | string  | Track title                |
# MAGIC | artist_name       | string  | Artist name                |
# MAGIC | album_name        | string  | Album name                 |
# MAGIC | added_date        | date    | Date track added           |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `search_queries_clean`
# MAGIC
# MAGIC All 604 searches you've made on Spotify, with intent flags.  
# MAGIC Use `WHERE NOT is_partial` for completed searches only.
# MAGIC
# MAGIC | Column                | Type      | Description                                         |
# MAGIC |-----------------------|-----------|-----------------------------------------------------|
# MAGIC | search_time           | timestamp | Timestamp of search                                 |
# MAGIC | search_query          | string    | What you typed                                      |
# MAGIC | search_platform       | string    | Raw platform string                                 |
# MAGIC | platform_clean        | string    | Normalized platform                                 |
# MAGIC | query_length          | int       | Character count of query                            |
# MAGIC | is_partial            | boolean   | True if query is 1–2 chars (mid-keystroke)          |
# MAGIC | had_click             | boolean   | True if you clicked a result                        |
# MAGIC | searchInteractionURIs | array     | List of Spotify URIs clicked from search results     |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `marquee_campaigns`
# MAGIC
# MAGIC 1,466 rows. Each row = one artist promotional campaign you were targeted with.  
# MAGIC _Note: does NOT mean you saw or clicked an ad — just that you were targeted._
# MAGIC
# MAGIC | Column           | Type    | Description                                         |
# MAGIC |------------------|---------|-----------------------------------------------------|
# MAGIC | artist_name      | string  | Artist who paid for the campaign                    |
# MAGIC | listener_segment | string  | Audience bucket (e.g. Previously Active Listeners)  |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `inferences`
# MAGIC
# MAGIC 575 rows. Each row = one advertising audience label Spotify assigned to you.  
# MAGIC Use to understand how Spotify/advertisers classify your behavior and interests.
# MAGIC
# MAGIC | Column           | Type    | Description                                         |
# MAGIC |------------------|---------|-----------------------------------------------------|
# MAGIC | inference_label  | string  | Full raw label string                               |
# MAGIC | category         | string  | Derived: middle segment of label (e.g. ArtistAffinity, Custom, EventAffinity) |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `daily_capsule`
# MAGIC
# MAGIC Daily listening summary with top tracks and artists per day.  
# MAGIC Lighter than `streaming_history_clean` — useful for quick trend queries.  
# MAGIC _Note: `topGenres` is empty in the raw data._
# MAGIC
# MAGIC | Column        | Type    | Description                                         |
# MAGIC |---------------|---------|-----------------------------------------------------|
# MAGIC | date          | date    | Calendar date                                       |
# MAGIC | stream_count  | int     | Number of streams that day                          |
# MAGIC | seconds_played| int     | Total seconds played that day                       |
# MAGIC | top_tracks    | array   | Top 10 tracks (name, streamCount, secondsPlayed)    |
# MAGIC | top_artists   | array   | Top 10 artists (name, streamCount, secondsPlayed)   |
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Table: `video_history`
# MAGIC
# MAGIC Play events from the 4 video streaming files (2024–2026).  
# MAGIC Identical schema to `streaming_history_clean`.  
# MAGIC Mostly music videos and video podcast episodes.
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Quick Join Reference
# MAGIC
# MAGIC - `streaming_history_clean` → `library_tracks`      ON `spotify_track_uri`  _(adds is_saved)_
# MAGIC - `streaming_history_clean` → `playlist_tracks`     ON `spotify_track_uri`  _(adds playlist context)_
# MAGIC - `streaming_history_clean` → `search_queries_clean` — no direct join key; correlate by timestamp window or artist/track name match
# MAGIC - `streaming_history_clean` → `marquee_campaigns`   ON `artist_name`        _(was this play ad-influenced?)_
# MAGIC - Use `streams_enriched` view for pre-joined library + playlist info
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ## Useful Filter Cheat Sheet
# MAGIC
# MAGIC - **Music only:** `WHERE content_type = 'track'`
# MAGIC - **Meaningful listens:** `WHERE engagement_tier IN ('partial', 'full')`
# MAGIC - **Full listens only:** `WHERE engagement_tier = 'full'`
# MAGIC - **Intentional plays:** `WHERE start_reason_clean = 'manual_select'`
# MAGIC - **Algorithm-driven plays:** `WHERE start_reason_clean = 'autoplay' AND shuffle = true`
# MAGIC - **Skipped tracks:** `WHERE end_reason_clean = 'skipped_fwd'`
# MAGIC - **Completed tracks:** `WHERE end_reason_clean = 'completed'`
# MAGIC - **iPhone only:** `WHERE device = 'iPhone'`
# MAGIC - **Offline plays:** `WHERE offline = true`
# MAGIC - **Non-incognito:** `WHERE incognito_mode = false`
# MAGIC - **Liked songs plays:** `WHERE is_saved = true` _(use streams_enriched view)_
# MAGIC - **Completed searches:** `WHERE NOT is_partial AND had_click = true` _(search_queries_clean)_