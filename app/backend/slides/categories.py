"""The five hub categories.

Each category is a box on the hub grid (3 columns, ordered) and maps to
a folder of slide modules under ``backend/slides/<category_id>/``. Adding a slide
to a category = drop a module in that folder with ``category="<id>"`` and import
it in the folder's ``__init__.py``.
"""
from __future__ import annotations

from .base import Category, register_category

register_category(Category(
    id="by_the_numbers",
    title="By The Numbers",
    description="Totals, top artists, tracks, and albums — by the number.",
    order=10,
))

register_category(Category(
    id="listening_behavior",
    title="Listening Behavior",
    description="How you listen, when you listen, and what not.",
    order=20,
))

register_category(Category(
    id="music_in_motion",
    title="Music in Motion",
    description="Your music taste moving through the past year.",
    order=30,
    allowed_windows=("1y", "year-*"),  # past 12 months OR a specific calendar year
    window_hint="One year time span only",
))

register_category(Category(
    id="library_cleanup",
    title="Library Cleanup",
    description="Tidy up your liked songs and playlists.",
    order=40,
))

register_category(Category(
    id="insights_deep_dive",
    title="Insights Deep Dive",
    description="Delve deep into your listening.",
    order=50,
))
