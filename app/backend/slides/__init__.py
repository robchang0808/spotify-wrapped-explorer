"""Slide package — importing it registers all categories and slides.

Structure:
  base.py          - Slide + Category dataclasses, registries, helpers
  categories.py    - the 5 hub categories
  <category_id>/   - one folder per category; each module registers a Slide

To add a slide: put a module in the right category folder, import it in that
folder's __init__.py. To add a category: add it in categories.py and create a
matching folder + __init__.py, then import the folder below.
"""
from .base import (  # noqa: F401  (re-exported)
    Slide,
    Category,
    register,
    register_category,
    all_slides,
    all_categories,
    slides_for_category,
)

# Register the categories first so slide registration can be validated against them.
from . import categories  # noqa: F401,E402

# Load every category package (import side effects register the slides).
from . import by_the_numbers      # noqa: F401,E402
from . import listening_behavior  # noqa: F401,E402
from . import music_in_motion     # noqa: F401,E402
from . import library_cleanup     # noqa: F401,E402
from . import insights_deep_dive  # noqa: F401,E402

from .base import validate_registry  # noqa: E402

validate_registry()
