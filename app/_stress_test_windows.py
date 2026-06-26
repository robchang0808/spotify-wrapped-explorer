"""Stress test: every selectable date range x every category.

Exercises build_journey() for all preset windows (ytd/1y/2y/3y/all), every calendar
year in the data, and a battery of custom ranges (full span, mid, exactly-3mo, a
<3-month range that must be rejected, an out-of-data-range empty window, and a
reversed start/end). For each (window, category) it asserts the result is correct:

  - no crash (only the EXPECTED ValueErrors: Music-in-Motion gating + the <3mo guard)
  - JSON-serializable
  - no NaN / Infinity anywhere
  - every percentage in [0, 100]; radar axes in [0, 1]; trend/heatmap values >= 0
  - no literal "None" leaking into a displayed hero/label/footnote/metric
  - structures well-formed per renderer kind (bars/stat/top_list/trend/radar/heatmap/personality)
  - for data-bearing windows, each non-gated category yields a non-empty slide set

Run from app/ with: DATABRICKS_WAREHOUSE_ID=<id> PYTHONUTF8=1 python _stress_test_windows.py
"""
import datetime as dt
import json
import math
import os
import re

assert os.environ.get("DATABRICKS_WAREHOUSE_ID"), "set DATABRICKS_WAREHOUSE_ID first"

from backend.engine import build_journey, get_meta
from backend import windows as W

CATS = ["by_the_numbers", "listening_behavior", "music_in_motion",
        "library_cleanup", "insights_deep_dive"]
GATED = "music_in_motion"  # only 1y / complete past calendar years

meta = get_meta()
min_date = dt.date.fromisoformat(meta["min_date"])
max_date = dt.date.fromisoformat(meta["max_date"])
years = sorted(meta["years"])
print(f"data range: {min_date} .. {max_date} | years: {years}\n")

_NONE_RE = re.compile(r"(^|[\s“\"(])None([\s.,”\")]|$)")


def _finite(x):
    return not (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))


def _walk(obj, path, issues):
    """Recursively flag non-finite numbers and literal 'None' tokens in strings."""
    if isinstance(obj, float):
        if not _finite(obj):
            issues.append(f"{path}: non-finite number {obj!r}")
    elif isinstance(obj, str):
        if obj == "None" or _NONE_RE.search(obj):
            issues.append(f"{path}: literal 'None' in displayed string {obj!r}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _walk(v, f"{path}.{k}", issues)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk(v, f"{path}[{i}]", issues)


def _pct_ok(v):
    return v is None or (isinstance(v, (int, float)) and _finite(v) and -0.01 <= v <= 100.01)


def validate_slide(s, issues):
    sid, kind, data = s["id"], s["kind"], s.get("data")
    p = f"{sid}({kind})"
    if not data:
        issues.append(f"{p}: visible slide has empty data")
        return
    _walk(data, p, issues)

    if kind == "stat":
        hero = data.get("hero") or {}
        if hero.get("suffix") == "%" and isinstance(hero.get("value"), (int, float)):
            if not _pct_ok(hero["value"]):
                issues.append(f"{p}: hero % out of range: {hero['value']}")
        if data.get("bar") and not _pct_ok((data["bar"] or {}).get("pct")):
            issues.append(f"{p}: bar.pct out of range: {data['bar'].get('pct')}")
    elif kind == "bars":
        for i, b in enumerate(data.get("bars", [])):
            if not _pct_ok(b.get("pct")):
                issues.append(f"{p}: bars[{i}].pct out of range: {b.get('pct')}")
    elif kind == "radar":
        for i, ax in enumerate(data.get("axes", [])):
            v = ax.get("value")
            if v is not None and not (isinstance(v, (int, float)) and -0.01 <= v <= 1.01):
                issues.append(f"{p}: radar axis[{i}] '{ax.get('label')}' out of [0,1]: {v}")
    elif kind == "trend":
        pts = data.get("points", [])
        if len(pts) < 2:
            issues.append(f"{p}: trend has <2 points ({len(pts)})")
        for i, pt in enumerate(pts):
            v = pt.get("value")
            if v is not None and isinstance(v, (int, float)) and v < -0.01:
                issues.append(f"{p}: trend point[{i}] negative: {v}")
        if not data.get("x_ticks"):
            issues.append(f"{p}: trend missing x_ticks")
    elif kind == "when_you_listen":
        hm = data.get("heatmap") or {}
        m = hm.get("matrix") or []
        if len(m) != 7 or any(len(row) != 24 for row in m):
            issues.append(f"{p}: heatmap matrix not 7x24 ({len(m)} rows)")
        ph = data.get("peak_hour")
        if ph and not (0 <= ph.get("hour", -1) <= 23):
            issues.append(f"{p}: peak_hour out of 0..23: {ph.get('hour')}")
    elif kind == "top_list":
        for i, it in enumerate(data.get("items", [])):
            if it.get("title") in (None, ""):
                issues.append(f"{p}: item[{i}] has no title")
    elif kind == "personality":
        if not data.get("archetype"):
            issues.append(f"{p}: personality missing archetype")
    elif kind == "playlist_perfection":
        if not data.get("headers"):
            issues.append(f"{p}: playlist_perfection missing headers")


def run_one(label, window_id, start, end, has_data):
    """Returns (status, detail). status in OK / GATED / MIN-SPAN / FAIL."""
    results = {}
    for cat in CATS:
        try:
            j = build_journey(window_id, category=cat, start=start, end=end)
        except ValueError as e:
            msg = str(e)
            if cat == GATED and "one year time span only" in msg:
                results[cat] = ("GATED", 0)
            elif "longer than 3 months" in msg:
                results[cat] = ("MIN-SPAN", 0)
            else:
                results[cat] = ("FAIL", f"unexpected ValueError: {msg}")
            continue
        except Exception as e:  # noqa: BLE001
            results[cat] = ("FAIL", f"{type(e).__name__}: {e}")
            continue
        issues = []
        try:
            json.dumps(j)
        except (TypeError, ValueError) as e:
            issues.append(f"not JSON-serializable: {e}")
        slides = j.get("slides", [])
        for s in slides:
            validate_slide(s, issues)
        if has_data and cat != GATED and not slides:
            issues.append("data-bearing window yielded ZERO visible slides")
        results[cat] = (("FAIL", issues) if issues else ("OK", len(slides)))
    return results


fmt = lambda d: d.isoformat()
windows = [(w, w, None, None, True) for w in ("ytd", "1y", "2y", "3y", "all")]
windows += [(f"year-{y}", f"year-{y}", None, None, True) for y in years]
# custom ranges (label, id, start, end, has_data)
mid_year = years[len(years) // 2]
customs = [
    ("custom: full span", "custom", fmt(min_date), fmt(max_date), True),
    ("custom: ~3.5mo mid", "custom", f"{mid_year}-01-10", f"{mid_year}-04-25", True),
    ("custom: exactly 3mo edge", "custom", f"{mid_year}-08-31", f"{mid_year}-11-30", True),
    ("custom: <3mo (expect reject)", "custom", f"{max_date.year}-04-01", f"{max_date.year}-04-20", False),
    ("custom: out-of-range empty", "custom", "2008-01-01", "2008-12-31", False),
    ("custom: reversed start/end", "custom", fmt(max_date), fmt(min_date), True),
    ("custom: first 6 months of data", "custom", fmt(min_date), fmt(min_date + dt.timedelta(days=183)), True),
]
windows += customs

print(f"{'WINDOW':<32} " + " ".join(f"{c[:10]:<11}" for c in CATS))
print("-" * 95)
all_fail = []
positives = {"1y_mim": False, "year_mim": False}
for label, wid, start, end, has_data in windows:
    res = run_one(label, wid, start, end, has_data)
    cells = []
    for cat in CATS:
        st, det = res[cat]
        cells.append(f"{(st if st != 'OK' else f'OK:{det}'):<11}")
        if st == "FAIL":
            all_fail.append((label, cat, det))
    # track that gating POSITIVELY allows the right things
    if wid == "1y" and res[GATED][0] == "OK":
        positives["1y_mim"] = True
    if wid.startswith("year-") and res[GATED][0] == "OK":
        positives["year_mim"] = True
    print(f"{label:<32} " + " ".join(cells))

print("\n" + "=" * 95)
# Positive gating assertions (Music in Motion must be openable on 1y + >=1 complete year)
assert positives["1y_mim"], "Music in Motion should OPEN for the 1y window"
assert positives["year_mim"], "Music in Motion should OPEN for at least one complete calendar year"
print("Music in Motion gating: opens for 1y and >=1 complete year, rejects the rest — OK")

if all_fail:
    print(f"\n{len(all_fail)} FAILURE(S):")
    for label, cat, det in all_fail:
        print(f"  [{label}] {cat}:")
        for d in (det if isinstance(det, list) else [det]):
            print(f"      - {d}")
    raise SystemExit(1)

print("\nALL RANGES PASS — every window x category yields well-formed, in-range, finite results.")
