"""The slide + category contracts and registries.

THIS IS THE EXTENSION POINT. The journey is organized into CATEGORIES (the hub
boxes), and each category contains SLIDES (the story cards).

To add a new slide:
  1. Drop a file in the category's folder, e.g. ``backend/slides/music_in_motion/new_artists.py``.
  2. In it, build a ``Slide(..., category="music_in_motion")`` and pass it to ``register()``.
  3. Import that module in the category package's ``__init__.py``.
  4. Add a JS renderer for its ``kind`` in ``static/js/renderers.js`` (or reuse an
     existing kind like ``top_list`` or ``stat``).

To add a new category: add a ``Category(...)`` in ``categories.py`` and create a
matching folder + package ``__init__.py``.

A slide is a declarative bundle of:
  - ``id``       : stable identifier (also the per-slide cache/grouping key)
  - ``kind``     : which frontend renderer draws it (many slides can share one)
  - ``category`` : which hub category it belongs to (must match a Category id)
  - ``title``    : eyebrow/section title
  - ``subtitle`` : one-line description
  - ``order``    : position within its category (ascending)
  - ``queries``  : {name -> SQL} parameterized with :start_date and :end_date
  - ``transform``: rows-by-query-name -> the JSON payload the renderer expects.
                   May include an optional ``recap`` {label, value} that the
                   closing slide collects automatically.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Optional

# rows-by-query-name  ->  renderer payload
TransformFn = Callable[[dict[str, list[dict]]], dict]


@dataclass(frozen=True)
class Category:
    id: str           # stable id, also the slide-folder name and API key
    title: str        # shown on the hub box and the deck cover
    description: str  # one-liner on the hub box
    order: int        # position in the hub grid (ascending)
    # If set, this category can only be opened for these window ids. Supports a
    # trailing-* wildcard (e.g. "year-*" matches any calendar-year window).
    # None = available for any window.
    allowed_windows: tuple[str, ...] | None = None
    # Optional message for the hub badge + backend error when the current window
    # isn't allowed; overrides the auto-generated list of allowed window labels.
    window_hint: str | None = None

    def as_dict(self, slide_count: int) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "order": self.order,
            "slide_count": slide_count,
            "allowed_windows": list(self.allowed_windows) if self.allowed_windows else None,
            "window_hint": self.window_hint,
        }


@dataclass(frozen=True)
class Slide:
    id: str
    kind: str
    category: str
    title: str
    subtitle: str
    order: int
    queries: dict[str, str]
    transform: Optional[TransformFn] = None
    # If True, the engine drops this slide from the journey when its transform
    # returns falsy/empty data (e.g. a window with no rows for this insight).
    hide_when_empty: bool = False
    # If False, this slide is excluded from the hub badge count. Use for slides
    # that are registered but can't render yet because they need data that isn't
    # present (so the badge advertises only the slides a listener will actually
    # see). They still auto-appear in the deck once their data lands.
    counts_in_badge: bool = True


# Spotify's `ts` is stored in UTC and the warehouse session timezone is UTC, so
# the stored `hour`/`date`/`day_of_week` columns are UTC. Any time-of-day or
# day-of-week analysis must convert to the LISTENER'S local zone first.
# This is per-deployment (one dataset = one listener) — set WRAPPED_LOCAL_TZ in
# app.yaml to the listener's IANA zone (e.g. "Europe/Madrid", "Asia/Tokyo");
# defaults to US Pacific. Every time-of-day slide reads this at import time.
LOCAL_TZ = os.environ.get("WRAPPED_LOCAL_TZ", "America/Los_Angeles")

# Seasons depend on the listener's hemisphere. Set WRAPPED_HEMISPHERE=south to flip
# (Dec–Feb = Summer, etc.); used by the seasonal_soundtrack slide.
HEMISPHERE = os.environ.get("WRAPPED_HEMISPHERE", "north").strip().lower()
_SEASON_NAMES = (("Summer", "Fall", "Winter", "Spring") if HEMISPHERE == "south"
                 else ("Winter", "Spring", "Summer", "Fall"))
# Display order follows the calendar month-groups [Dec-Feb, Mar-May, Jun-Aug, Sep-Nov].
SEASON_ORDER = {name: i for i, name in enumerate(_SEASON_NAMES)}


def season_case_sql(date_expr: str = "date") -> str:
    """A SQL CASE mapping a month to a season name, hemisphere-aware (WRAPPED_HEMISPHERE)."""
    n = _SEASON_NAMES
    return (f"CASE WHEN MONTH({date_expr}) IN (12, 1, 2) THEN '{n[0]}' "
            f"WHEN MONTH({date_expr}) IN (3, 4, 5) THEN '{n[1]}' "
            f"WHEN MONTH({date_expr}) IN (6, 7, 8) THEN '{n[2]}' "
            f"ELSE '{n[3]}' END")


_SLIDES: list[Slide] = []
_CATEGORIES: list[Category] = []


def register_category(category: Category) -> Category:
    if any(c.id == category.id for c in _CATEGORIES):
        raise ValueError(f"Duplicate category id registered: {category.id!r}")
    _CATEGORIES.append(category)
    return category


def register(slide: Slide) -> Slide:
    if any(s.id == slide.id for s in _SLIDES):
        raise ValueError(f"Duplicate slide id registered: {slide.id!r}")
    _SLIDES.append(slide)
    return slide


def all_categories() -> list[Category]:
    return sorted(_CATEGORIES, key=lambda c: (c.order, c.id))


def all_slides() -> list[Slide]:
    return sorted(_SLIDES, key=lambda s: (s.order, s.id))


def slides_for_category(category_id: str) -> list[Slide]:
    # Sort WITHIN the category so `order` is genuinely category-scoped (the
    # documented contract), independent of other categories' order values.
    return sorted(
        (s for s in _SLIDES if s.category == category_id),
        key=lambda s: (s.order, s.id),
    )


def validate_registry() -> None:
    """Fail fast if a slide points at a category that doesn't exist."""
    known = {c.id for c in _CATEGORIES}
    for s in _SLIDES:
        if s.category not in known:
            raise ValueError(
                f"Slide {s.id!r} has category {s.category!r}, which is not registered. "
                f"Known categories: {sorted(known)}"
            )


# ---- small shared helpers for transforms -------------------------------------

def first_row(rows: list[dict]) -> dict:
    """Return the first row, or an empty dict if the query returned nothing."""
    return rows[0] if rows else {}


def num(value, default=0):
    """Coerce a possibly-None numeric to a plain number."""
    return default if value is None else value


def commafy(value) -> str:
    """Thousands-separated string for an int-ish value ('15014' -> '15,014')."""
    try:
        return f"{int(round(float(value))):,}"
    except (TypeError, ValueError):
        return "0"


_MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def pretty_date(iso: str | None) -> str | None:
    """'2024-07-13' -> 'Jul 13, 2024'. Pass-through on anything unexpected."""
    if not iso:
        return None
    try:
        y, m, d = (int(p) for p in iso.split("-")[:3])
        return f"{_MONTHS[m]} {d}, {y}"
    except (ValueError, IndexError):
        return iso


def pretty_month(iso: str | None, short_year: bool = False) -> str | None:
    """'2025-11-01' -> 'Nov 2025' (or 'Nov ’25' if short_year)."""
    if not iso:
        return None
    try:
        y, m = (int(p) for p in iso.split("-")[:2])
        return f"{_MONTHS[m]} ’{y % 100:02d}" if short_year else f"{_MONTHS[m]} {y}"
    except (ValueError, IndexError):
        return iso
