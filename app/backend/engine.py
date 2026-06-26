"""The Wrapped engine: data metadata + building a journey for a window + category.

Responsibilities:
  - discover the data's date range and available calendar years (cached for the
    process lifetime — the history is effectively static between deploys)
  - expose the hub categories (with slide counts)
  - run the slides of a chosen category for a resolved window, concurrently
  - shape each slide via its transform and assemble the journey payload
  - cache assembled journeys per (category, resolved [start, end])
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from . import windows
from .slides import all_categories, all_slides, slides_for_category
from .warehouse import run_query

log = logging.getLogger("wrapped.engine")

_META_SQL = """
SELECT MIN(date) AS min_date, MAX(date) AS max_date
FROM spotify_dash.spotify.streaming_history_clean
"""
_YEARS_SQL = """
SELECT DISTINCT year FROM spotify_dash.spotify.streaming_history_clean
WHERE year IS NOT NULL ORDER BY year DESC
"""

_meta_lock = threading.Lock()
_meta_cache: dict | None = None

_journey_lock = threading.Lock()
_journey_cache: dict[str, dict] = {}


def _categories_payload() -> list[dict]:
    """The hub categories with their badge slide counts. Counts only slides flagged
    counts_in_badge (excludes placeholder slides awaiting data they don't have yet),
    so the badge advertises the number a listener will actually see."""
    return [
        c.as_dict(sum(1 for s in slides_for_category(c.id) if s.counts_in_badge))
        for c in all_categories()
    ]


def get_meta() -> dict:
    """Date range, calendar years, selectable windows, and hub categories (cached)."""
    global _meta_cache
    if _meta_cache is not None:
        return _meta_cache
    with _meta_lock:
        if _meta_cache is not None:
            return _meta_cache
        row = run_query(_META_SQL)[0]
        # MIN/MAX over an empty (or all-NULL-date) table return NULL — surface a clean,
        # intelligible error instead of a cryptic TypeError from fromisoformat(None).
        # (Matters during a single-tenant data swap: the table is transiently empty
        # mid re-ingestion, and a genuinely empty export hits the same path.)
        if not row.get("min_date") or not row.get("max_date"):
            raise RuntimeError(
                "no listening history found in spotify_dash.spotify.streaming_history_clean")
        min_date = dt.date.fromisoformat(row["min_date"])
        max_date = dt.date.fromisoformat(row["max_date"])
        years = [r["year"] for r in run_query(_YEARS_SQL)]
        _meta_cache = {
            "min_date": min_date.isoformat(),
            "max_date": max_date.isoformat(),
            "years": years,
            "windows": windows.preset_windows(min_date, max_date),
            "categories": _categories_payload(),
        }
        return _meta_cache


def _resolve(window_id: str, start: str | None, end: str | None) -> windows.Window:
    meta = get_meta()
    return windows.resolve(
        window_id,
        dt.date.fromisoformat(meta["min_date"]),
        dt.date.fromisoformat(meta["max_date"]),
        start=start,
        end=end,
    )


def _category_obj(category_id: str | None):
    if not category_id:
        return None
    for c in all_categories():
        if c.id == category_id:
            return c
    return None


def _category_info(category_id: str | None) -> dict | None:
    c = _category_obj(category_id)
    return {"id": c.id, "title": c.title, "description": c.description} if c else None


def build_journey(
    window_id: str,
    category: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict:
    """Resolve the window, run the category's slides concurrently, return the journey.

    If ``category`` is None, all slides are included (back-compat / full journey).
    """
    window = _resolve(window_id, start, end)

    # Guard 1: a window must span at least 3 months to be worth a story.
    if not windows.meets_min_span(window):
        raise ValueError("Please choose a time period longer than 3 months.")

    # Guard 2: some categories are gated to specific windows (e.g. Music in
    # Motion = Past 12 months only). The frontend hides the box, but defend here.
    cat_obj = _category_obj(category)
    if cat_obj and cat_obj.allowed_windows:
        meta = get_meta()
        mind = dt.date.fromisoformat(meta["min_date"])
        maxd = dt.date.fromisoformat(meta["max_date"])
        matches = any(window.id == w or (w.endswith("*") and window.id.startswith(w[:-1]))
                      for w in cat_obj.allowed_windows)
        # The window must also be a COMPLETE span — fully backed by data — so a
        # partial current year (e.g. 2026 Jan–May) is rejected even though it is a
        # year selection. The upper bound (end within data) applies to every window.
        # The lower bound (start within data) is only meaningful for fixed-start
        # windows like year-YYYY; trailing/cumulative presets (1y/all/ytd) anchor on
        # the data max and are complete by construction, so they're exempt — this is
        # what makes "Past 12 months" always openable even on a <12-month export.
        covered = window.end <= maxd and (window.id in {"1y", "all", "ytd"} or mind <= window.start)
        if not (matches and covered):
            if cat_obj.window_hint:
                raise ValueError(f"“{cat_obj.title}”: {cat_obj.window_hint.lower()}.")
            labels = " / ".join(windows.resolve(w, mind, maxd).label
                                for w in cat_obj.allowed_windows if not w.endswith("*"))
            raise ValueError(f"“{cat_obj.title}” is only available for: {labels}.")

    cat_info = _category_info(category)
    cache_key = f"{category or 'all'}::{window.start.isoformat()}::{window.end.isoformat()}"

    with _journey_lock:
        cached = _journey_cache.get(cache_key)
    if cached is not None:
        # Echo back the requested window id/label even on a cache hit.
        return {**cached, "window": window.as_dict()}

    slides = slides_for_category(category) if category else all_slides()
    params = {"start_date": window.start, "end_date": window.end}

    # Flatten to (slide_id, query_name, sql) and run every query concurrently.
    # A single failing query is isolated to its slide (returns []) rather than
    # aborting the whole journey — important for the "just drop in a slide" model.
    tasks = [(s.id, qname, qsql) for s in slides for qname, qsql in s.queries.items()]
    raw: dict[str, dict[str, list[dict]]] = {s.id: {} for s in slides}

    def _run(task):
        sid, qname, qsql = task
        try:
            return sid, qname, run_query(qsql, params)
        except Exception:
            log.exception("query failed: slide=%s query=%s", sid, qname)
            return sid, qname, []

    if tasks:
        with ThreadPoolExecutor(max_workers=min(8, len(tasks))) as pool:
            for sid, qname, rows in pool.map(_run, tasks):
                raw[sid][qname] = rows

    out_slides = []
    for s in slides:
        # A buggy transform on one slide must not blank the entire journey.
        try:
            data = s.transform(raw[s.id]) if s.transform else raw[s.id]
        except Exception:
            log.exception("transform failed; dropping slide=%s", s.id)
            continue
        if s.hide_when_empty and not data:
            continue
        out_slides.append({
            "id": s.id,
            "kind": s.kind,
            "category": s.category,
            "title": s.title,
            "subtitle": s.subtitle,
            "order": s.order,
            "data": data,
        })

    journey = {"window": window.as_dict(), "category": cat_info, "slides": out_slides}
    # Cache preset/year windows (a small, bounded key set). Skip the custom
    # window, whose [start, end] space is client-controlled and unbounded.
    if window.id != "custom":
        with _journey_lock:
            _journey_cache[cache_key] = journey
    return journey
