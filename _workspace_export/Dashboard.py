# Databricks notebook source
# MAGIC %md
# MAGIC # 🎵 Spotify Wrapped — Dashboard queries
# MAGIC Organized to mirror the web app's **category hub**. Each section maps to an app
# MAGIC category (folder `app/backend/slides/<category_id>/`). Add a new insight by
# MAGIC writing its query under the right category here, then porting it to a slide module.
# MAGIC
# MAGIC Categories: By The Numbers · Listening Behavior · Music in Motion ·
# MAGIC Library Cleanup · Insights Deep Dive.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Set your time window here — change these two lines for any mode
# MAGIC DROP TEMPORARY VARIABLE IF EXISTS start_date;
# MAGIC DROP TEMPORARY VARIABLE IF EXISTS end_date;
# MAGIC DECLARE start_date DATE DEFAULT '2026-01-01';   -- Wrapped on demand: Jan 1 this year
# MAGIC DECLARE end_date   DATE DEFAULT '2026-06-01';   -- Always latest record
# MAGIC
# MAGIC -- For "Past 12 months":   start_date = DATEADD(YEAR, -1, (SELECT MAX(date) FROM spotify_dash.spotify.streaming_history_clean))
# MAGIC -- For "Full year 2024":   start_date = '2024-01-01', end_date = '2024-12-31'
# MAGIC -- For "All time":         start_date = '2019-11-01', end_date = (SELECT MAX(date) FROM spotify_dash.spotify.streaming_history_clean)
# MAGIC -- For "2 years to date":  start_date = DATEADD(YEAR, -2, (SELECT MAX(date) FROM spotify_dash.spotify.streaming_history_clean))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 📐 Calculation standard (rankings vs totals)
# MAGIC **Rankings** (top artists / tracks / albums / genres, month-by-month #1, seasonal
# MAGIC top artist+track, most-replayed day, favorites/forgotten, should-be-liked,
# MAGIC undersaved artists, the 1% rule, ahead of the curve) count a play **only if
# MAGIC `engagement_tier IN ('partial','full')`** (a listen longer than 30s) and are ordered
# MAGIC by **play count**.
# MAGIC
# MAGIC **Totals** (hours / days / streams) and **behavioral** metrics (skip rate,
# MAGIC attention-span mix, when/where you listen, director-vs-passenger, personality)
# MAGIC keep all non-ghost plays: `engagement_tier IN ('accidental','skip','partial','full')`.

# COMMAND ----------

# MAGIC %md
# MAGIC # 📊 Category: By The Numbers
# MAGIC App id `by_the_numbers` — totals, top artists, top tracks, top albums.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Year in Numbers
# MAGIC #### Total hours, days listening, unique artists, unique tracks, listening streak

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Filtered out ghost plays
# MAGIC SELECT
# MAGIC   SUM(ms_played) / 1000.0                    AS total_seconds,
# MAGIC   ROUND(SUM(ms_played) / 60000.0, 1)        AS total_minutes,
# MAGIC   ROUND(SUM(ms_played) / 3600000.0, 1)      AS total_hours,
# MAGIC   ROUND(SUM(ms_played) / 86400000.0, 1)     AS total_days,
# MAGIC   COUNT(DISTINCT date)                      AS days_with_listening,
# MAGIC   COUNT(DISTINCT artist_name)               AS unique_artists,
# MAGIC   COUNT(DISTINCT spotify_track_uri)         AS unique_tracks,
# MAGIC   COUNT(*)                                  AS total_streams,
# MAGIC   COUNT(DISTINCT album_name)                AS unique_albums,
# MAGIC   MAX(gap_days)                             AS max_gap_days
# MAGIC FROM (
# MAGIC   SELECT
# MAGIC     ms_played,
# MAGIC     date,
# MAGIC     artist_name,
# MAGIC     spotify_track_uri,
# MAGIC     album_name,
# MAGIC     DATEDIFF(date, LAG(date) OVER (ORDER BY date)) AS gap_days
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND CURRENT_DATE()
# MAGIC     AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC )

# COMMAND ----------

# MAGIC %md
# MAGIC ## Top Artists
# MAGIC #### Top artists ranked by play count

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Ranking: count a play only if >30s (engagement_tier partial/full); ranked by play count
# MAGIC WITH artist_day_stats AS (
# MAGIC   SELECT
# MAGIC     artist_name,
# MAGIC     date,
# MAGIC     SUM(ms_played) / 60000.0 AS minutes_played_on_day
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND artist_name IS NOT NULL
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- keep "biggest day" consistent with the >30s ranking
# MAGIC   GROUP BY artist_name, date
# MAGIC ),
# MAGIC artist_max_day AS (
# MAGIC   SELECT
# MAGIC     artist_name,
# MAGIC     date AS max_engaged_day,
# MAGIC     minutes_played_on_day AS max_engaged_day_minutes,
# MAGIC     ROW_NUMBER() OVER (PARTITION BY artist_name ORDER BY minutes_played_on_day DESC, date ASC) AS rn
# MAGIC   FROM artist_day_stats
# MAGIC )
# MAGIC SELECT
# MAGIC   a.artist_name,
# MAGIC   ROUND(SUM(a.ms_played) / 3600000.0, 1)      AS hours_played,
# MAGIC   ROUND(SUM(a.ms_played) / 60000.0, 1)        AS minutes_played,
# MAGIC   ROUND(SUM(a.ms_played) / 1000.0, 1)         AS seconds_played,
# MAGIC   COUNT(*)                                    AS total_plays,
# MAGIC   COUNT(DISTINCT a.spotify_track_uri)         AS unique_tracks,
# MAGIC   m.max_engaged_day,
# MAGIC   ROUND(m.max_engaged_day_minutes, 1)         AS max_engaged_day_minutes
# MAGIC FROM spotify_dash.spotify.streaming_history_clean a
# MAGIC LEFT JOIN artist_max_day m
# MAGIC   ON a.artist_name = m.artist_name AND m.rn = 1
# MAGIC WHERE a.date BETWEEN start_date AND end_date
# MAGIC   AND a.artist_name IS NOT NULL
# MAGIC   AND a.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC GROUP BY a.artist_name, m.max_engaged_day, m.max_engaged_day_minutes
# MAGIC ORDER BY total_plays DESC, minutes_played DESC, a.artist_name ASC
# MAGIC LIMIT 5;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Top Tracks
# MAGIC #### Top tracks by play count

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Ranking: count a play only if >30s (engagement_tier partial/full); ranked by play count
# MAGIC WITH track_day_stats AS (
# MAGIC   SELECT
# MAGIC     track_name,
# MAGIC     artist_name,
# MAGIC     album_name,
# MAGIC     spotify_track_uri,
# MAGIC     date,
# MAGIC     SUM(ms_played) / 60000.0 AS minutes_played_on_day
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC   GROUP BY track_name, artist_name, album_name, spotify_track_uri, date
# MAGIC ),
# MAGIC track_max_day AS (
# MAGIC   SELECT
# MAGIC     track_name,
# MAGIC     artist_name,
# MAGIC     album_name,
# MAGIC     spotify_track_uri,
# MAGIC     date AS max_played_day,
# MAGIC     minutes_played_on_day AS max_played_day_minutes,
# MAGIC     ROW_NUMBER() OVER (PARTITION BY track_name, artist_name, album_name, spotify_track_uri ORDER BY minutes_played_on_day DESC, date ASC) AS rn
# MAGIC   FROM track_day_stats
# MAGIC )
# MAGIC SELECT
# MAGIC   t.track_name,
# MAGIC   t.artist_name,
# MAGIC   t.album_name,
# MAGIC   COUNT(*)                                   AS play_count,
# MAGIC   ROUND(SUM(t.ms_played) / 60000.0, 1)       AS total_minutes,
# MAGIC   ROUND(SUM(t.ms_played) / 3600000.0, 1)     AS total_hours,
# MAGIC   ROUND(SUM(t.ms_played) / 1000.0, 1)        AS total_seconds,
# MAGIC   SUM(CASE WHEN t.end_reason_clean = 'completed' THEN 1 ELSE 0 END) AS full_listens,
# MAGIC   m.max_played_day,
# MAGIC   ROUND(m.max_played_day_minutes, 1)         AS max_played_day_minutes
# MAGIC FROM spotify_dash.spotify.streaming_history_clean t
# MAGIC LEFT JOIN track_max_day m
# MAGIC   ON t.track_name = m.track_name
# MAGIC   AND t.artist_name = m.artist_name
# MAGIC   AND t.album_name = m.album_name
# MAGIC   AND t.spotify_track_uri = m.spotify_track_uri
# MAGIC   AND m.rn = 1
# MAGIC WHERE t.date BETWEEN start_date AND end_date
# MAGIC   AND t.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC GROUP BY t.track_name, t.artist_name, t.album_name, t.spotify_track_uri, m.max_played_day, m.max_played_day_minutes
# MAGIC ORDER BY play_count DESC, total_minutes DESC, t.track_name ASC
# MAGIC LIMIT 5;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Top Albums
# MAGIC #### Top albums ranked by play count

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH album_day_stats AS (
# MAGIC   SELECT
# MAGIC     album_name,
# MAGIC     artist_name,
# MAGIC     date,
# MAGIC     SUM(ms_played) / 60000.0 AS minutes_played_on_day
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND album_name IS NOT NULL
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC   GROUP BY album_name, artist_name, date
# MAGIC ),
# MAGIC album_max_day AS (
# MAGIC   SELECT
# MAGIC     album_name,
# MAGIC     artist_name,
# MAGIC     date AS max_played_day,
# MAGIC     minutes_played_on_day AS max_played_day_minutes,
# MAGIC     ROW_NUMBER() OVER (PARTITION BY album_name, artist_name ORDER BY minutes_played_on_day DESC, date ASC) AS rn
# MAGIC   FROM album_day_stats
# MAGIC )
# MAGIC SELECT
# MAGIC   t.album_name,
# MAGIC   t.artist_name,
# MAGIC   COUNT(*)                                   AS play_count,
# MAGIC   ROUND(SUM(t.ms_played) / 3600000.0, 2)     AS total_hours,
# MAGIC   ROUND(SUM(t.ms_played) / 60000.0, 2)       AS total_minutes,
# MAGIC   ROUND(SUM(t.ms_played) / 1000.0, 2)        AS total_seconds,
# MAGIC   m.max_played_day,
# MAGIC   ROUND(m.max_played_day_minutes, 2)         AS max_played_day_minutes
# MAGIC FROM spotify_dash.spotify.streaming_history_clean AS t
# MAGIC LEFT JOIN album_max_day m
# MAGIC   ON t.album_name = m.album_name
# MAGIC   AND t.artist_name = m.artist_name
# MAGIC   AND m.rn = 1
# MAGIC WHERE t.date BETWEEN start_date AND end_date
# MAGIC   AND t.album_name IS NOT NULL
# MAGIC   AND t.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC GROUP BY t.album_name, t.artist_name, m.max_played_day, m.max_played_day_minutes
# MAGIC ORDER BY play_count DESC
# MAGIC LIMIT 5;

# COMMAND ----------

# MAGIC %md
# MAGIC ## On Heavy Rotation
# MAGIC #### Most plays of one song in a single (local) day

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Most replayed in a single day (LOCAL day via from_utc_timestamp)
# MAGIC SELECT track_name, artist_name, play_date, plays
# MAGIC FROM (
# MAGIC   SELECT track_name, artist_name, spotify_track_uri,
# MAGIC     DATE(from_utc_timestamp(ts, 'America/Los_Angeles')) AS play_date,
# MAGIC     COUNT(*) AS plays
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC     AND track_name IS NOT NULL
# MAGIC   GROUP BY track_name, artist_name, spotify_track_uri,
# MAGIC     DATE(from_utc_timestamp(ts, 'America/Los_Angeles'))
# MAGIC )
# MAGIC ORDER BY plays DESC, play_date ASC
# MAGIC LIMIT 1;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Listening Coverage
# MAGIC #### Days you pressed play vs total days in the window

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   COUNT(DISTINCT date)                 AS days_listened,
# MAGIC   DATEDIFF(end_date, start_date) + 1   AS days_in_window,
# MAGIC   ROUND(100.0 * COUNT(DISTINCT date) / (DATEDIFF(end_date, start_date) + 1), 1) AS coverage_pct
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full');

# COMMAND ----------

# MAGIC %md
# MAGIC ## Listening Time, In Perspective
# MAGIC #### Total listening time expressed as plays of your #1 song.
# MAGIC #### Song length = MEDIAN ms_played among COMPLETED plays (robust to the
# MAGIC #### occasional inflated ms_played; MAX is not). Falls back to MAX if never completed.

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH totals AS (
# MAGIC   SELECT SUM(ms_played) AS total_ms
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC ),
# MAGIC top_song AS (
# MAGIC   SELECT track_name, artist_name,
# MAGIC     COUNT(*) AS play_count,
# MAGIC     COALESCE(
# MAGIC       percentile(CASE WHEN end_reason_clean = 'completed' THEN ms_played END, 0.5),
# MAGIC       MAX(ms_played)
# MAGIC     ) AS song_len_ms
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- #1-song ranking: count a play only if >30s (matches Top Tracks)
# MAGIC     AND track_name IS NOT NULL
# MAGIC   GROUP BY track_name, artist_name, spotify_track_uri
# MAGIC   ORDER BY play_count DESC, song_len_ms DESC
# MAGIC   LIMIT 1
# MAGIC )
# MAGIC SELECT
# MAGIC   s.track_name, s.artist_name,
# MAGIC   ROUND(s.song_len_ms / 1000.0, 0)      AS song_len_seconds,
# MAGIC   t.total_ms,
# MAGIC   ROUND(t.total_ms / s.song_len_ms, 0)  AS times_through_top_song
# MAGIC FROM totals t CROSS JOIN top_song s;

# COMMAND ----------

# MAGIC %md
# MAGIC # 🎧 Category: Listening Behavior
# MAGIC App id `listening_behavior` — how and when you listen.

# COMMAND ----------

# MAGIC %md
# MAGIC ## How You Listen
# MAGIC #### Shuffle vs intentional split, skip rate, average listen depth, offline plays

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   ROUND(100.0 * SUM(CASE WHEN shuffle = true THEN 1 ELSE 0 END) / COUNT(*), 1)  AS shuffle,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN shuffle = false THEN 1 ELSE 0 END) / COUNT(*), 1) AS intentional,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN end_reason_clean = 'skipped_fwd' THEN 1 ELSE 0 END) / COUNT(*), 1) AS skip_rate,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN end_reason_clean = 'completed' THEN 1 ELSE 0 END) / COUNT(*), 1)   AS completion_rate,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN offline = true THEN 1 ELSE 0 END) / COUNT(*), 1)  AS offline_listen,
# MAGIC   CONCAT(
# MAGIC     CAST(FLOOR(AVG(ms_played) / 60000) AS STRING), 'm ',
# MAGIC     CAST(FLOOR(MOD(AVG(ms_played) / 1000, 60)) AS STRING), 's'
# MAGIC   ) AS avg_time_listened
# MAGIC FROM spotify_dash.spotify.streams_enriched
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full');

# COMMAND ----------

# MAGIC %md
# MAGIC ## When You Listen
# MAGIC #### Heatmap of hour x weekday, peak listening hour, best listening day, avg hours per weekday
# MAGIC ####
# MAGIC #### IMPORTANT: `ts` is stored in UTC and the warehouse session timezone is UTC, so the
# MAGIC #### stored `hour`/`date`/`day_of_week` columns are UTC. Time-of-day and day-of-week
# MAGIC #### analysis below converts to LOCAL time with `from_utc_timestamp(ts, 'America/Los_Angeles')`
# MAGIC #### (PST/PDT, handles daylight saving). Without this the heatmap is shifted ~7-8h and looks
# MAGIC #### like heavy pre-dawn listening with an empty afternoon.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Peak single day (local time)
# MAGIC SELECT
# MAGIC   local_date AS date,
# MAGIC   COUNT(*) AS total_plays,
# MAGIC   ROUND(SUM(ms_played) / 3600000.0, 1) AS total_hours,
# MAGIC   ROUND(SUM(ms_played) / 60000.0, 1)   AS total_minutes
# MAGIC FROM (
# MAGIC   SELECT ms_played, DATE(from_utc_timestamp(ts, 'America/Los_Angeles')) AS local_date
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC )
# MAGIC GROUP BY local_date
# MAGIC ORDER BY total_hours DESC
# MAGIC LIMIT 1;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Day of week listening analysis (local time): average + total hours per weekday
# MAGIC SELECT
# MAGIC   weekday_num,
# MAGIC   CASE weekday_num
# MAGIC     WHEN 1 THEN 'Sunday'
# MAGIC     WHEN 2 THEN 'Monday'
# MAGIC     WHEN 3 THEN 'Tuesday'
# MAGIC     WHEN 4 THEN 'Wednesday'
# MAGIC     WHEN 5 THEN 'Thursday'
# MAGIC     WHEN 6 THEN 'Friday'
# MAGIC     WHEN 7 THEN 'Saturday'
# MAGIC   END AS weekday_name,
# MAGIC   ROUND(SUM(ms_played) / 3600000.0 / COUNT(DISTINCT local_date), 2) AS avg_hours_listened,
# MAGIC   ROUND(SUM(ms_played) / 3600000.0, 2) AS total_hours_listened
# MAGIC FROM (
# MAGIC   SELECT ms_played,
# MAGIC     DAYOFWEEK(from_utc_timestamp(ts, 'America/Los_Angeles')) AS weekday_num,
# MAGIC     DATE(from_utc_timestamp(ts, 'America/Los_Angeles'))      AS local_date
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC )
# MAGIC GROUP BY weekday_num
# MAGIC ORDER BY weekday_num;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Hour x weekday heatmap (local time): hours listened per (weekday, hour) cell
# MAGIC SELECT
# MAGIC   weekday_num,
# MAGIC   CASE weekday_num
# MAGIC     WHEN 1 THEN 'Sun' WHEN 2 THEN 'Mon' WHEN 3 THEN 'Tue' WHEN 4 THEN 'Wed'
# MAGIC     WHEN 5 THEN 'Thu' WHEN 6 THEN 'Fri' WHEN 7 THEN 'Sat'
# MAGIC   END AS weekday_name,
# MAGIC   hour_local AS hour,
# MAGIC   ROUND(SUM(ms_played) / 3600000.0, 2) AS hours_listened,
# MAGIC   COUNT(*) AS plays
# MAGIC FROM (
# MAGIC   SELECT ms_played,
# MAGIC     DAYOFWEEK(from_utc_timestamp(ts, 'America/Los_Angeles')) AS weekday_num,
# MAGIC     HOUR(from_utc_timestamp(ts, 'America/Los_Angeles'))      AS hour_local
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC )
# MAGIC GROUP BY weekday_num, hour_local
# MAGIC ORDER BY weekday_num, hour_local;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Director vs Passenger
# MAGIC #### How songs start: you picked it, skipped to it, or autoplay served it

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   COUNT(*) AS total,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN start_reason_clean IN ('manual_select','play_button')        THEN 1 ELSE 0 END) / COUNT(*), 1) AS chose_pct,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN start_reason_clean IN ('user_skip_fwd','user_skip_back')      THEN 1 ELSE 0 END) / COUNT(*), 1) AS skipped_to_pct,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN start_reason_clean IN ('autoplay','app_resume','remote_device') THEN 1 ELSE 0 END) / COUNT(*), 1) AS autoplay_pct
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full');

# COMMAND ----------

# MAGIC %md
# MAGIC ## Skip Trigger
# MAGIC #### When you skip (end_reason_clean='skipped_fwd'), how long first?

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   ROUND(percentile(ms_played, 0.5) / 1000.0, 1) AS median_skip_seconds,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN ms_played < 5000  THEN 1.0 ELSE 0 END), 0) AS pct_under_5s,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN ms_played < 30000 THEN 1.0 ELSE 0 END), 0) AS pct_under_30s,
# MAGIC   COUNT(*) AS total_skips
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND end_reason_clean = 'skipped_fwd';

# COMMAND ----------

# MAGIC %md
# MAGIC ## Attention Span
# MAGIC #### Engagement-tier mix (ghost plays excluded)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT engagement_tier, COUNT(*) AS plays,
# MAGIC   ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY engagement_tier ORDER BY plays DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Where You Listen
# MAGIC #### Device mix behind your plays

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT device, COUNT(*) AS plays,
# MAGIC   ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY device ORDER BY plays DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Listening Personality
# MAGIC #### Behaviour metrics that drive the archetype. The app derives the label via a
# MAGIC #### 2x2 — intent: (chose + skipped-to) >= autoplay  ->  director, else passenger;
# MAGIC #### depth: full_pct >= 50%  ->  deep, else restless — plus a Night-Owl/Early-Bird
# MAGIC #### prefix from the peak local hour and a shuffle note. Every driver below is also
# MAGIC #### shown on the slide, so the label is self-justifying. Metrics:

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   COUNT(*) AS total,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN shuffle = true THEN 1.0 ELSE 0 END), 1) AS shuffle_pct,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN start_reason_clean IN ('manual_select','play_button')          THEN 1.0 ELSE 0 END), 1) AS chose_pct,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN start_reason_clean IN ('user_skip_fwd','user_skip_back')        THEN 1.0 ELSE 0 END), 1) AS skipped_to_pct,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN start_reason_clean IN ('autoplay','app_resume','remote_device') THEN 1.0 ELSE 0 END), 1) AS autoplay_pct,
# MAGIC   ROUND(100.0 * AVG(CASE WHEN engagement_tier = 'full'         THEN 1.0 ELSE 0 END), 1) AS full_pct
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full');

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Peak local listening hour (drives the Night-Owl / Early-Bird prefix)
# MAGIC SELECT HOUR(from_utc_timestamp(ts, 'America/Los_Angeles')) AS local_hour, COUNT(*) AS plays
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY HOUR(from_utc_timestamp(ts, 'America/Los_Angeles'))
# MAGIC ORDER BY plays DESC, local_hour ASC
# MAGIC LIMIT 1;

# COMMAND ----------

# MAGIC %md
# MAGIC # 🚀 Category: Music in Motion
# MAGIC App id `music_in_motion` — how your taste evolves over your past year. In the app
# MAGIC this section is gated to the **Past 12 months** window, so run with
# MAGIC `start_date = DATEADD(YEAR,-1,(SELECT MAX(date) ...))`, `end_date = MAX(date)`.
# MAGIC The `listening_anniversary` cell is ALL-TIME (ignores the window).

# COMMAND ----------

# MAGIC %md
# MAGIC ## Your Year in Motion
# MAGIC #### Hours per month (line chart in the app; peak month highlighted)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT DATE_TRUNC('MONTH', date) AS month,
# MAGIC        ROUND(SUM(ms_played) / 3600000.0, 1) AS hours
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY DATE_TRUNC('MONTH', date) ORDER BY month;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Busiest vs Quietest Month

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH m AS (
# MAGIC   SELECT DATE_TRUNC('MONTH', date) AS month, ROUND(SUM(ms_played)/3600000.0,1) AS hours
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   GROUP BY DATE_TRUNC('MONTH', date)
# MAGIC )
# MAGIC SELECT * FROM m ORDER BY hours DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Top Artist, Month by Month
# MAGIC #### #1 artist (by play count) each month. (Your Eras = collapse consecutive same-artist months into runs; done in the app off this play-count ranking. No separate Eras SQL.)

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH monthly AS (
# MAGIC   SELECT DATE_TRUNC('MONTH', date) AS month, artist_name, COUNT(*) AS plays
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC     AND artist_name IS NOT NULL
# MAGIC   GROUP BY DATE_TRUNC('MONTH', date), artist_name
# MAGIC ),
# MAGIC ranked AS (
# MAGIC   SELECT month, artist_name, plays,
# MAGIC     ROW_NUMBER() OVER (PARTITION BY month ORDER BY plays DESC, artist_name ASC) AS rn
# MAGIC   FROM monthly
# MAGIC )
# MAGIC SELECT month, artist_name, plays FROM ranked WHERE rn = 1 ORDER BY month;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Artists That Stuck vs Faded
# MAGIC #### Artists first heard within the window, and how many months they persisted (stuck = many months, faded = 1).

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH first_play AS (
# MAGIC   SELECT artist_name, MIN(ts) AS first_ts
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE engagement_tier IN ('accidental', 'skip', 'partial', 'full') AND artist_name IS NOT NULL
# MAGIC   GROUP BY artist_name
# MAGIC ),
# MAGIC discovered AS (SELECT artist_name FROM first_play WHERE first_ts >= start_date)
# MAGIC SELECT s.artist_name,
# MAGIC   COUNT(DISTINCT DATE_TRUNC('MONTH', s.date)) AS months_active,
# MAGIC   ROUND(SUM(s.ms_played)/3600000.0,1) AS hours, COUNT(*) AS plays
# MAGIC FROM spotify_dash.spotify.streaming_history_clean s
# MAGIC JOIN discovered d ON s.artist_name = d.artist_name
# MAGIC WHERE s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY s.artist_name ORDER BY months_active DESC, hours DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Seasonal Soundtrack
# MAGIC #### Top artist + top track per season

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH base AS (
# MAGIC   SELECT CASE WHEN MONTH(date) IN (12,1,2) THEN 'Winter' WHEN MONTH(date) IN (3,4,5) THEN 'Spring'
# MAGIC               WHEN MONTH(date) IN (6,7,8) THEN 'Summer' ELSE 'Fall' END AS season,
# MAGIC          artist_name, track_name, ms_played, engagement_tier
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND content_type = 'track' AND artist_name IS NOT NULL AND track_name IS NOT NULL
# MAGIC ),
# MAGIC -- Top artist / top track rank by PLAY COUNT and only count plays >30s (the ranking
# MAGIC -- rule). The per-season `hours` below stays a true total, so it keeps all plays.
# MAGIC art AS (SELECT season, artist_name AS top_artist,
# MAGIC   ROW_NUMBER() OVER (PARTITION BY season ORDER BY COUNT(*) DESC, artist_name) rn
# MAGIC   FROM base WHERE engagement_tier IN ('partial', 'full') GROUP BY season, artist_name),
# MAGIC -- top track by SONG identity (name + artist), carrying the track's own artist
# MAGIC trk AS (SELECT season, track_name AS top_track, artist_name AS track_artist,
# MAGIC   ROW_NUMBER() OVER (PARTITION BY season ORDER BY COUNT(*) DESC, track_name) rn
# MAGIC   FROM base WHERE engagement_tier IN ('partial', 'full') GROUP BY season, track_name, artist_name),
# MAGIC hrs AS (SELECT season, ROUND(SUM(ms_played)/3600000.0,1) hours FROM base GROUP BY season)
# MAGIC SELECT h.season, a.top_artist, t.top_track, t.track_artist, h.hours
# MAGIC FROM hrs h LEFT JOIN art a ON h.season=a.season AND a.rn=1 LEFT JOIN trk t ON h.season=t.season AND t.rn=1;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Listening Anniversary (ALL-TIME) + First Song

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT MIN(date) AS first_date, MAX(date) AS last_date,
# MAGIC   DATEDIFF(MAX(date), MIN(date)) AS span_days, COUNT(*) AS total_streams
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE engagement_tier IN ('accidental', 'skip', 'partial', 'full');

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Your very first song ever played
# MAGIC SELECT track_name, artist_name, CAST(ts AS DATE) AS played_date
# MAGIC FROM spotify_dash.spotify.streaming_history_clean
# MAGIC WHERE content_type = 'track' AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND track_name IS NOT NULL
# MAGIC ORDER BY ts ASC LIMIT 1;

# COMMAND ----------

# MAGIC %md
# MAGIC # 🧹 Category: Library Cleanup
# MAGIC App id `library_cleanup` — tidy up saved songs & playlists. Join key: spotify_track_uri.
# MAGIC NOTE: library_tracks uses the `artist` column (not `artist_name`).

# COMMAND ----------

# MAGIC %md
# MAGIC ## Favorites
# MAGIC #### Liked songs ranked by plays in the window (top 10)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT l.track_name, l.artist, COUNT(s.spotify_track_uri) AS plays
# MAGIC FROM spotify_dash.spotify.library_tracks l
# MAGIC LEFT JOIN spotify_dash.spotify.streaming_history_clean s
# MAGIC   ON l.spotify_track_uri = s.spotify_track_uri
# MAGIC   AND s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC GROUP BY l.track_name, l.artist, l.spotify_track_uri
# MAGIC ORDER BY plays DESC, l.track_name ASC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Forgotten Favorites
# MAGIC #### Liked songs ranked by FEWEST plays (bottom 10; 0-play likes kept via the ON-clause filter)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT l.track_name, l.artist, COUNT(s.spotify_track_uri) AS plays
# MAGIC FROM spotify_dash.spotify.library_tracks l
# MAGIC LEFT JOIN spotify_dash.spotify.streaming_history_clean s
# MAGIC   ON l.spotify_track_uri = s.spotify_track_uri
# MAGIC   AND s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC GROUP BY l.track_name, l.artist, l.spotify_track_uri
# MAGIC ORDER BY plays ASC, l.track_name ASC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Liked, But Skipped
# MAGIC #### Liked songs with the highest skip rate (min 5 plays in window)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT l.track_name, l.artist,
# MAGIC   COUNT(*) AS plays,
# MAGIC   SUM(CASE WHEN s.end_reason_clean = 'skipped_fwd' THEN 1 ELSE 0 END) AS skips,
# MAGIC   ROUND(100.0 * SUM(CASE WHEN s.end_reason_clean = 'skipped_fwd' THEN 1 ELSE 0 END) / COUNT(*), 0) AS skip_pct
# MAGIC FROM spotify_dash.spotify.library_tracks l
# MAGIC JOIN spotify_dash.spotify.streaming_history_clean s
# MAGIC   ON l.spotify_track_uri = s.spotify_track_uri
# MAGIC WHERE s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY l.track_name, l.artist, l.spotify_track_uri
# MAGIC HAVING COUNT(*) >= 5
# MAGIC ORDER BY skip_pct DESC, plays DESC, l.track_name ASC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Gathering Dust
# MAGIC #### Liked songs you played in the window but haven't returned to (oldest last-play first)

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT l.track_name, l.artist,
# MAGIC   MAX(s.date) AS last_played,
# MAGIC   DATEDIFF(end_date, MAX(s.date)) AS days_ago,
# MAGIC   COUNT(*) AS plays
# MAGIC FROM spotify_dash.spotify.library_tracks l
# MAGIC JOIN spotify_dash.spotify.streaming_history_clean s
# MAGIC   ON l.spotify_track_uri = s.spotify_track_uri
# MAGIC WHERE s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC GROUP BY l.track_name, l.artist, l.spotify_track_uri
# MAGIC ORDER BY last_played ASC, plays DESC, l.track_name ASC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Should Be Liked
# MAGIC #### Most-played songs NOT in your library (is_saved = false), top 10

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Consolidate by (track_name, artist_name) so multi-URI releases of one song
# MAGIC -- aren't split, and exclude anything already liked by identity (not just exact URI).
# MAGIC SELECT s.track_name, s.artist_name, COUNT(*) AS plays
# MAGIC FROM spotify_dash.spotify.streams_enriched s
# MAGIC WHERE s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC   AND s.track_name IS NOT NULL
# MAGIC   AND NOT EXISTS (
# MAGIC     SELECT 1 FROM spotify_dash.spotify.library_tracks l
# MAGIC     WHERE l.track_name = s.track_name AND l.artist = s.artist_name
# MAGIC   )
# MAGIC GROUP BY s.track_name, s.artist_name
# MAGIC ORDER BY plays DESC, s.track_name ASC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Love Them, Didn't Save Them
# MAGIC #### Heavy-play artists with few/no liked songs. Score = plays / (liked songs + 1).

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH plays AS (
# MAGIC   SELECT artist_name, COUNT(*) AS plays
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC     AND artist_name IS NOT NULL
# MAGIC   GROUP BY artist_name
# MAGIC ),
# MAGIC likes AS (
# MAGIC   SELECT LOWER(TRIM(artist)) AS artist_key, COUNT(*) AS liked_songs
# MAGIC   FROM spotify_dash.spotify.library_tracks GROUP BY LOWER(TRIM(artist))
# MAGIC )
# MAGIC SELECT p.artist_name, p.plays, COALESCE(k.liked_songs, 0) AS liked_songs
# MAGIC FROM plays p LEFT JOIN likes k ON LOWER(TRIM(p.artist_name)) = k.artist_key
# MAGIC WHERE p.plays >= 30
# MAGIC ORDER BY (p.plays / (COALESCE(k.liked_songs, 0) + 1)) DESC, p.plays DESC, p.artist_name ASC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Playlist Perfection
# MAGIC #### Playlist snapshot (not windowed): count, total songs, biggest, smallest, quietest

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH pl AS (
# MAGIC   SELECT playlist_name, COUNT(*) AS tracks, MAX(added_date) AS last_add
# MAGIC   FROM spotify_dash.spotify.playlist_tracks GROUP BY playlist_name
# MAGIC )
# MAGIC SELECT
# MAGIC   (SELECT COUNT(*) FROM pl) AS playlist_count,
# MAGIC   (SELECT COUNT(DISTINCT spotify_track_uri) FROM spotify_dash.spotify.playlist_tracks) AS total_tracks,
# MAGIC   b.playlist_name  AS biggest_name,  b.tracks    AS biggest_tracks,
# MAGIC   s.playlist_name  AS smallest_name, s.tracks    AS smallest_tracks,
# MAGIC   st.playlist_name AS stalest_name,  st.last_add AS stalest_date,
# MAGIC   DATEDIFF(end_date, st.last_add) AS stalest_days
# MAGIC FROM      (SELECT playlist_name, tracks   FROM pl ORDER BY tracks DESC,  playlist_name ASC LIMIT 1) b
# MAGIC CROSS JOIN (SELECT playlist_name, tracks   FROM pl ORDER BY tracks ASC,   playlist_name ASC LIMIT 1) s
# MAGIC CROSS JOIN (SELECT playlist_name, last_add FROM pl ORDER BY last_add ASC, playlist_name ASC LIMIT 1) st;

# COMMAND ----------

# MAGIC %md
# MAGIC # 🔬 Category: Insights Deep Dive
# MAGIC App id `insights_deep_dive` — deeper, surprising patterns about your taste.
# MAGIC
# MAGIC **6 of these 7 slides need the enrichment pipeline.** Run
# MAGIC `Spotify Dashboard/Enrichment Pipeline` first — those slides read the
# MAGIC `streams_full` view (streams ⨝ `track_metadata` / `artist_genres` /
# MAGIC `track_audio_features`). **The 1% Rule needs no enrichment.** The app hides any
# MAGIC enrichment slide whose query returns nothing, so the deck stays clean until the
# MAGIC tables are populated, then the slides light up automatically.
# MAGIC
# MAGIC SQL below mirrors the slide modules in
# MAGIC `app/backend/slides/insights_deep_dive/` — the modules use named params
# MAGIC `:start_date` / `:end_date`; here they map to the `start_date` / `end_date`
# MAGIC variables declared at the top of the notebook.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Your Sound Profile · needs enrichment
# MAGIC #### Play-weighted average audio features → radar. From ReccoBeats via streams_full.

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC   ROUND(AVG(energy), 3)        AS energy,
# MAGIC   ROUND(AVG(danceability), 3)  AS danceability,
# MAGIC   ROUND(AVG(valence), 3)       AS valence,
# MAGIC   ROUND(AVG(acousticness), 3)  AS acousticness,
# MAGIC   ROUND(AVG(speechiness), 3)   AS speechiness,
# MAGIC   ROUND(AVG(liveness), 3)      AS liveness,
# MAGIC   ROUND(AVG(tempo), 0)         AS tempo,
# MAGIC   COUNT(*)                     AS n
# MAGIC FROM spotify_dash.spotify.streams_full
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND energy IS NOT NULL;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Your Genres · needs enrichment
# MAGIC #### Top 8 genres by plays. Genre tags come from the primary artist (artist_genres).

# COMMAND ----------

# MAGIC %sql
# MAGIC WITH g AS (
# MAGIC   SELECT explode(artist_genres) AS genre
# MAGIC   FROM spotify_dash.spotify.streams_full
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC     AND artist_genres IS NOT NULL
# MAGIC )
# MAGIC SELECT genre, COUNT(*) AS plays,
# MAGIC   ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
# MAGIC FROM g
# MAGIC WHERE genre IS NOT NULL
# MAGIC GROUP BY genre
# MAGIC ORDER BY plays DESC, genre ASC
# MAGIC LIMIT 8;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Energy by Time of Day · needs enrichment
# MAGIC #### Avg track energy (×100) across LOCAL hours. ts is UTC → from_utc_timestamp to America/Los_Angeles.

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT HOUR(from_utc_timestamp(ts, 'America/Los_Angeles')) AS h,
# MAGIC        ROUND(AVG(energy) * 100, 1) AS energy_pct,
# MAGIC        COUNT(*) AS n
# MAGIC FROM spotify_dash.spotify.streams_full
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND energy IS NOT NULL
# MAGIC GROUP BY HOUR(from_utc_timestamp(ts, 'America/Los_Angeles'))
# MAGIC ORDER BY h;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Music Age · needs enrichment
# MAGIC #### Play-weighted avg release year + top-3 decade mix. Two queries (stats, decades).

# COMMAND ----------

# MAGIC %sql
# MAGIC -- stats
# MAGIC SELECT ROUND(AVG(release_year), 0) AS avg_year,
# MAGIC        MIN(release_year) AS oldest, MAX(release_year) AS newest, COUNT(*) AS n
# MAGIC FROM spotify_dash.spotify.streams_full
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND release_year IS NOT NULL AND release_year > 1900;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- decades
# MAGIC SELECT (release_year - (release_year % 10)) AS decade, COUNT(*) AS plays,
# MAGIC   ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 0) AS pct
# MAGIC FROM spotify_dash.spotify.streams_full
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND release_year IS NOT NULL AND release_year > 1900
# MAGIC GROUP BY (release_year - (release_year % 10))
# MAGIC ORDER BY plays DESC, decade ASC
# MAGIC LIMIT 3;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Mainstream-o-meter · needs enrichment
# MAGIC #### Play-weighted avg Spotify popularity (0–100) + your most-played deep cut. Two queries.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- avg
# MAGIC SELECT ROUND(AVG(track_popularity), 0) AS avg_pop, COUNT(*) AS n
# MAGIC FROM spotify_dash.spotify.streams_full
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND track_popularity IS NOT NULL;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- deep_cut: most-played track with the lowest current popularity
# MAGIC -- (consolidated by song identity, NOT spotify_track_uri, so multi-URI songs
# MAGIC --  aren't fragmented across the play count + HAVING gate)
# MAGIC SELECT track_name, artist_name, COUNT(*) AS plays, MIN(track_popularity) AS popularity
# MAGIC FROM spotify_dash.spotify.streams_full
# MAGIC WHERE date BETWEEN start_date AND end_date
# MAGIC   AND engagement_tier IN ('accidental', 'skip', 'partial', 'full')
# MAGIC   AND track_popularity IS NOT NULL
# MAGIC   AND track_name IS NOT NULL AND artist_name IS NOT NULL
# MAGIC GROUP BY track_name, artist_name
# MAGIC HAVING COUNT(*) >= 5
# MAGIC ORDER BY popularity ASC, plays DESC, track_name ASC
# MAGIC LIMIT 1;

# COMMAND ----------

# MAGIC %md
# MAGIC ## The 1% Rule · NO enrichment (always shows)
# MAGIC #### Per-track play-count histogram. The app derives top-1% / top-10 share + a Gini
# MAGIC #### coefficient from this compact result (no enrichment needed).

# COMMAND ----------

# MAGIC %sql
# MAGIC -- consolidate by song identity (track_name, artist_name), NOT spotify_track_uri:
# MAGIC -- the same song lives under multiple URIs (single vs album), which would otherwise
# MAGIC -- fragment one song into several "tracks" and split its plays, corrupting the
# MAGIC -- concentration / Gini math this slide reports.
# MAGIC SELECT plays, COUNT(*) AS n_tracks
# MAGIC FROM (
# MAGIC   SELECT COUNT(*) AS plays
# MAGIC   FROM spotify_dash.spotify.streaming_history_clean
# MAGIC   WHERE date BETWEEN start_date AND end_date
# MAGIC     AND engagement_tier IN ('partial', 'full')   -- a play counts toward the ranking only if >30s
# MAGIC     AND content_type = 'track'
# MAGIC     AND track_name IS NOT NULL AND artist_name IS NOT NULL
# MAGIC   GROUP BY track_name, artist_name
# MAGIC )
# MAGIC GROUP BY plays
# MAGIC ORDER BY plays DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC ## Ahead of the Curve · needs enrichment
# MAGIC #### Now-popular tracks (current popularity >= 60) you started playing earliest.
# MAGIC #### CAVEAT: Spotify exposes only *current* popularity (no historical) — honest proxy.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- consolidate by song identity (not URI) so a song isn't duplicated across list
# MAGIC -- rows, its plays aren't split, and first_play is the song's true earliest play.
# MAGIC -- popularity = MAX across the song's URIs; the >=60 gate moves to HAVING.
# MAGIC SELECT s.track_name, s.artist_name,
# MAGIC        MAX(tm.popularity) AS popularity,
# MAGIC        MIN(s.date)        AS first_play,
# MAGIC        COUNT(*)           AS plays
# MAGIC FROM spotify_dash.spotify.streaming_history_clean s
# MAGIC JOIN spotify_dash.spotify.track_metadata tm ON s.spotify_track_uri = tm.spotify_track_uri
# MAGIC WHERE s.date BETWEEN start_date AND end_date
# MAGIC   AND s.engagement_tier IN ('partial', 'full')   -- a play counts only if >30s (consistent ranking definition)
# MAGIC   AND s.track_name IS NOT NULL AND s.artist_name IS NOT NULL
# MAGIC GROUP BY s.track_name, s.artist_name
# MAGIC HAVING MAX(tm.popularity) >= 60 AND COUNT(*) >= 3
# MAGIC ORDER BY first_play ASC, popularity DESC, s.track_name ASC
# MAGIC LIMIT 10;
