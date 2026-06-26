# Databricks notebook source
# Confirm your files are there
display(dbutils.fs.ls("/Volumes/spotify_dash/spotify_raw/raw_files/streaming/"))
display(dbutils.fs.ls("/Volumes/spotify_dash/spotify_raw/raw_files/account/"))


# COMMAND ----------

# MAGIC %sql
# MAGIC CREATE SCHEMA IF NOT EXISTS spotify_dash.spotify;

# COMMAND ----------

BASE_STREAMING = "/Volumes/spotify_dash/spotify_raw/raw_files/streaming"
BASE_ACCOUNT   = "/Volumes/spotify_dash/spotify_raw/raw_files/account"