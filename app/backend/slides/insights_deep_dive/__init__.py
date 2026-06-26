"""Insights Deep Dive category — deeper, surprising, computed patterns.

ENRICHMENT: most slides here read from tables produced by the pipeline in
``enrichment/`` (the ``Enrichment Pipeline`` Databricks notebook builds
track_metadata, artist_metadata, artist_genres, track_audio_features, and the
joined ``streams_full`` view). Those slides set ``hide_when_empty=True`` and their
transforms return None when the enrichment columns are empty, so the whole category
degrades gracefully until the pipeline has run — only ``one_percent_rule`` (which
needs no enrichment) shows until then. The ``enrichment/`` folder is NOT imported
here (it's a data pipeline, not a slide).
"""
from . import your_sound_profile     # noqa: F401  (radar; needs track_audio_features)
from . import energy_by_time_of_day  # noqa: F401  (needs track_audio_features)
from . import music_age              # noqa: F401  (needs broad release-year coverage)
from . import one_percent_rule       # noqa: F401  (no enrichment needed)
# --- robust slides added to round the section out to 7 visible ---
from . import marathon_sessions      # noqa: F401  (behavioral; no enrichment)
from . import day_part_personas      # noqa: F401  (needs track_audio_features)
from . import did_you_click          # noqa: F401  (search data; no enrichment)
from . import happiest_saddest       # noqa: F401  (needs track_audio_features)
# --- coded but data-starved (popularity/genres empty); hide until that data lands ---
from . import your_genres            # noqa: F401  (needs artist_genres)
from . import mainstream_o_meter     # noqa: F401  (needs track_metadata popularity)
from . import ahead_of_the_curve     # noqa: F401  (needs track_metadata popularity)
