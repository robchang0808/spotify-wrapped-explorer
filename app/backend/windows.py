"""Time-window resolution for the Wrapped journey.

A "window" maps a user-facing choice (YTD, past N years, a calendar year,
all-time, or a custom range) onto a concrete ``[start, end]`` date pair that the
slide queries are parameterized with.

All "to-date" windows anchor on the latest date present in the data (the data
max), NOT today's date, so the journey always ends on a day that actually has
listening history.
"""
from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    id: str          # canonical id echoed back to the client
    label: str       # human label shown in the UI ("2026 year-to-date")
    start: dt.date
    end: dt.date

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
        }


def _minus_years(d: dt.date, years: int) -> dt.date:
    """Subtract whole years, clamping Feb 29 -> Feb 28 on non-leap years."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


# A window must span at least this many months to be worth a Wrapped story.
MIN_WINDOW_MONTHS = 3


def span_months(start: dt.date, end: dt.date) -> int:
    """Whole months from start to end (so start + N months <= end => returns >= N).

    Counts by a day-clamped month anniversary rather than a naive day-of-month
    comparison, so an edge-of-month span like Aug 31 -> Nov 30 correctly counts as 3
    (Aug 31 + 3 months clamps to Nov 30, the month's last day), instead of being
    under-counted to 2 and falsely failing the >= 3-month rule.
    """
    months = (end.year - start.year) * 12 + (end.month - start.month)
    # The `months`-th month-anniversary of `start`, with the day clamped to the
    # target month's length (so Aug 31 + 3mo is Nov 30, not an invalid Nov 31).
    carry, tm0 = divmod(start.month - 1 + months, 12)
    ty, tm = start.year + carry, tm0 + 1
    td = min(start.day, calendar.monthrange(ty, tm)[1])
    if end < dt.date(ty, tm, td):
        months -= 1
    return months


def meets_min_span(window: "Window") -> bool:
    return span_months(window.start, window.end) >= MIN_WINDOW_MONTHS


def preset_windows(min_date: dt.date, max_date: dt.date) -> list[dict]:
    """Selectable windows for the intro picker, each resolved so the client knows
    its [start, end] (used to enforce the >= 3-month rule at selection time).

    We deliberately do NOT pre-flag/disable short windows in the UI — the rule is
    only surfaced as a prompt if a too-short window is actually chosen.
    """
    specs = [
        ("ytd", "preset"), ("1y", "preset"), ("2y", "preset"), ("3y", "preset"), ("all", "preset"),
    ]
    specs += [(f"year-{y}", "year") for y in range(max_date.year, min_date.year - 1, -1)]

    out = []
    for wid, group in specs:
        w = resolve(wid, min_date, max_date)
        out.append({
            "id": w.id,
            "label": w.label,
            "group": group,
            "start": w.start.isoformat(),
            "end": w.end.isoformat(),
        })
    return out


def resolve(
    window_id: str,
    min_date: dt.date,
    max_date: dt.date,
    start: str | None = None,
    end: str | None = None,
) -> Window:
    """Resolve a window id (+ optional custom start/end) into a Window."""
    anchor = max_date
    wid = (window_id or "ytd").strip().lower()

    if wid == "ytd":
        return Window("ytd", f"{anchor.year} year-to-date", dt.date(anchor.year, 1, 1), anchor)
    if wid == "1y":
        return Window("1y", "Past 12 months", _minus_years(anchor, 1), anchor)
    if wid == "2y":
        return Window("2y", "Past 2 years", _minus_years(anchor, 2), anchor)
    if wid == "3y":
        return Window("3y", "Past 3 years", _minus_years(anchor, 3), anchor)
    if wid == "all":
        return Window("all", "All time", min_date, anchor)
    if wid.startswith("year-"):
        year = int(wid.split("-", 1)[1])
        return Window(wid, str(year), dt.date(year, 1, 1), dt.date(year, 12, 31))
    if wid == "custom":
        if not start or not end:
            raise ValueError("custom window requires both start and end (YYYY-MM-DD)")
        s = dt.date.fromisoformat(start)
        e = dt.date.fromisoformat(end)
        if s > e:
            s, e = e, s
        return Window("custom", f"{s.isoformat()} → {e.isoformat()}", s, e)

    # Unknown id -> safe default.
    return Window("ytd", f"{anchor.year} year-to-date", dt.date(anchor.year, 1, 1), anchor)
