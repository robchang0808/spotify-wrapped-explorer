"""Local end-to-end backend smoke test (run from app/ with venv python).

Exercises: warehouse connection + named params, get_meta() (incl. categories),
and build_journey() per category, asserting payloads are JSON-serializable and
well-shaped.
"""
import json
import os

assert os.environ.get("DATABRICKS_WAREHOUSE_ID"), "set DATABRICKS_WAREHOUSE_ID first"

from backend.engine import build_journey, get_meta

meta = get_meta()
cats = {c["id"]: c for c in meta["categories"]}
print("CATEGORIES:")
for c in meta["categories"]:
    print(f"  {c['order']:>3}  {c['id']:<20} {c['slide_count']} slides  - {c['title']}")

# Expected category shape
assert [c["id"] for c in meta["categories"]] == [
    "by_the_numbers", "listening_behavior", "music_in_motion",
    "library_cleanup", "insights_deep_dive",
], "unexpected category set/order"
assert cats["by_the_numbers"]["slide_count"] == 7
assert cats["listening_behavior"]["slide_count"] == 7
assert cats["library_cleanup"]["slide_count"] == 7
assert cats["music_in_motion"]["slide_count"] == 7
assert cats["music_in_motion"]["allowed_windows"] == ["1y", "year-*"], "music_in_motion gated to one-year windows"
assert cats["insights_deep_dive"]["slide_count"] == 7  # 7 live; 4 data-starved excluded (counts_in_badge=False)

# Per-category journeys for a populated window.
WIN = "2y"
expected = {
    "by_the_numbers": ["year_in_numbers", "top_artists", "top_tracks", "top_albums",
                       "most_replayed_day", "listening_coverage", "time_in_perspective"],
    "listening_behavior": ["how_you_listen", "when_you_listen", "director_vs_passenger",
                           "skip_trigger", "attention_span", "where_you_listen",
                           "listening_personality"],
    "library_cleanup": ["favorites", "forgotten_favorites", "liked_but_skip", "gathering_dust",
                        "should_be_liked", "artists_barely_saved", "playlist_perfection"],
}
for cat, exp_ids in expected.items():
    j = build_journey(WIN, category=cat)
    json.dumps(j)  # must be JSON-serializable
    ids = [s["id"] for s in j["slides"]]
    print(f"\n=== {cat} ({j['category']['title'] if j['category'] else '-'}) -> {ids}")
    assert ids == exp_ids, f"{cat}: expected {exp_ids}, got {ids}"
    assert j["category"] and j["category"]["id"] == cat
    # every populated slide should expose a recap line for the outro
    for s in j["slides"]:
        assert s["data"].get("recap"), f"{cat}/{s['id']} missing recap"
    recaps = [s["data"]["recap"] for s in j["slides"]]
    if recaps:
        print("   recaps:", [(r["label"], r["value"]) for r in recaps])

# Focused check on the new By-The-Numbers slides (accuracy eyeball + asserts).
btn = {s["id"]: s["data"] for s in build_journey(WIN, category="by_the_numbers")["slides"]}
mr = btn["most_replayed_day"]
cov = btn["listening_coverage"]
persp = btn["time_in_perspective"]
print("\n--- new By-The-Numbers slides (window=%s) ---" % WIN)
print("  most_replayed_day:", mr["hero"]["value"], "|", mr.get("footnote"))
print("  listening_coverage:", cov["hero"]["value"], cov["hero"].get("suffix"), "|", cov.get("footnote"), "| bar", cov["bar"]["pct"])
print("  time_in_perspective:", persp["hero"]["value"], "|", persp.get("footnote"))
assert mr["hero"]["value"] > 0, "most_replayed should be > 0"
assert 0 < cov["hero"]["value"] <= 100, "coverage pct out of range"
assert cov["bar"]["pct"] == cov["hero"]["value"], "coverage bar should match pct"
assert persp["hero"]["value"] > 0, "perspective times should be > 0"

# Focused check on the new Listening Behavior slides.
lb = {s["id"]: s["data"] for s in build_journey(WIN, category="listening_behavior")["slides"]}
dvp = lb["director_vs_passenger"]
st = lb["skip_trigger"]
asp = lb["attention_span"]
wyl_dev = lb["where_you_listen"]
pers = lb["listening_personality"]
print("\n--- new Listening Behavior slides (window=%s) ---" % WIN)
print("  director_vs_passenger:", dvp["headline"], "|", [(b["label"], b["pct"]) for b in dvp["bars"]])
assert abs(sum(b["pct"] for b in dvp["bars"]) - 100) < 0.5, "director bars should sum ~100%"
print("  skip_trigger:", st["hero"]["value"], st["hero"]["unit"], "|", [(s["label"], s["value"]) for s in st["stats"]])
print("  attention_span:", asp["headline"], "|", [(b["label"], b["pct"]) for b in asp["bars"]])
print("  where_you_listen:", wyl_dev["headline"], "|", [(b["label"], b["pct"]) for b in wyl_dev["bars"]])
print("  PERSONALITY:", pers["archetype"], "::", pers["tagline"])
print("     traits:", [(t["label"], t["value"]) for t in pers["traits"]], "|", pers.get("footnote"))
assert pers["archetype"] and pers["traits"], "personality must produce an archetype + traits"

# Focused check on the new Library Cleanup slides.
lc = {s["id"]: s["data"] for s in build_journey(WIN, category="library_cleanup")["slides"]}
print("\n--- new Library Cleanup slides (window=%s) ---" % WIN)
for sid in ("favorites", "forgotten_favorites", "liked_but_skip", "gathering_dust",
            "should_be_liked", "artists_barely_saved"):
    d = lc[sid]
    n = len(d.get("items", []))
    head = d["items"][0] if d.get("items") else None
    print(f"  {sid}: {n} items | {d.get('headline')} | top:",
          (head["title"], head.get("metric"), head.get("metric_unit")) if head else None)
    assert n > 0, f"{sid} returned no items"
pp = lc["playlist_perfection"]
print("  playlist_perfection: headers=", [(h["value"], h["label"]) for h in pp["headers"]],
      "| rows:", [(r["left"], r["name"], r["value"], r["unit"]) for r in pp["rows"]])
assert pp["headers"] and pp["headers"][0]["value"] > 0, "playlist_perfection needs header counts"
assert len(pp["rows"]) == 3, "playlist_perfection needs 3 detail rows"

# Insights Deep Dive: 4 robust slides (marathon_sessions + did_you_click need no
# enrichment; day_part_personas + happiest_saddest need audio features) join the 3
# always-robust ones. music_age (sparse release-year) + genres/mainstream/ahead
# (empty popularity/genres) stay hidden until that data lands.
idd = build_journey(WIN, category="insights_deep_dive")
idd_ids = [s["id"] for s in idd["slides"]]
print("\n--- Insights Deep Dive (window=%s) ---" % WIN)
print("  visible slides:", idd_ids)
assert "one_percent_rule" in idd_ids, "one_percent_rule should always show"
known = {"your_sound_profile", "your_genres", "energy_by_time_of_day", "music_age",
         "mainstream_o_meter", "ahead_of_the_curve", "one_percent_rule",
         "marathon_sessions", "day_part_personas", "did_you_click", "happiest_saddest"}
assert set(idd_ids) <= known, f"unexpected insights slide id: {idd_ids}"
# The 4 new robust slides should render for this populated window.
for sid in ("marathon_sessions", "day_part_personas", "did_you_click", "happiest_saddest"):
    assert sid in idd_ids, f"{sid} should render for window {WIN}"
idd_data = {s["id"]: s["data"] for s in idd["slides"]}
ms = idd_data["marathon_sessions"]; dpp = idd_data["day_part_personas"]
dyc = idd_data["did_you_click"]; hs = idd_data["happiest_saddest"]
print("  marathon_sessions:", ms["hero"]["value"], "songs |", ms["hero"]["unit"],
      "|", [(s["label"], s["value"]) for s in ms["stats"]])
print("  day_part_personas:", dpp["archetype"], "::", dpp["tagline"][:60],
      "|", [(t["label"], t.get("lines", t.get("value"))) for t in dpp["traits"]])
print("  did_you_click:", dyc["hero"]["value"], dyc["hero"]["suffix"],
      "|", [(s["label"], s["value"]) for s in dyc["stats"]])
print("  happiest_saddest:", [(it.get("section"), it["title"], it["metric"]) for it in hs["items"][:2]],
      "... %d items |" % len(hs["items"]), hs.get("caption"))
assert ms["hero"]["value"] > 0, "marathon needs a longest-binge track count"
assert dpp["archetype"].startswith("The ") and len(dpp["traits"]) >= 3, "personas need an archetype + per-block traits"
assert 0 <= dyc["hero"]["value"] <= 100, "search CTR out of range"
assert hs["items"] and any(it.get("section") for it in hs["items"]), "happiest_saddest needs sectioned items"
opr = next(s for s in idd["slides"] if s["id"] == "one_percent_rule")["data"]
print("  1%% rule: hero=%s%s | %s" % (opr["hero"]["value"], opr["hero"]["suffix"], opr["hero"]["label"]))
assert 0 < opr["hero"]["value"] <= 100, "top-1% share out of range"
assert "stats" not in opr and "footnote" not in opr and "unit" not in opr["hero"], \
    "1%% rule should show only the headline figure (no other metrics)"
json.dumps(idd)

# Music in Motion is gated to the Past 12 months (1y) window.
mim = build_journey("1y", category="music_in_motion")
mim_ids = [s["id"] for s in mim["slides"]]
print("\n--- Music in Motion (window=1y) ---")
assert mim_ids == ["year_in_motion", "busiest_quietest_month", "top_artist_monthly",
                   "your_eras", "artists_stuck_faded", "seasonal_soundtrack",
                   "listening_anniversary"], f"unexpected music_in_motion ids: {mim_ids}"
mm = {s["id"]: s["data"] for s in mim["slides"]}
yim = mm["year_in_motion"]
print("  year_in_motion: %d months | x_ticks %s | footnote: %s"
      % (len(yim["points"]), yim.get("x_ticks"), yim.get("footnote")))
assert len(yim["points"]) >= 2 and yim.get("x_ticks"), "year_in_motion needs a charted series + x-axis ticks"
eras = mm["your_eras"]["items"]
print("  your_eras:", [(e["title"], e["subtitle"], e["metric"]) for e in eras])
assert 1 <= len(eras) <= 3, "expected up to 3 eras"
tam = mm["top_artist_monthly"]["items"]
print("  top_artist_monthly: %d months | first: %s (%s)" % (len(tam), tam[0]["title"], tam[0]["subtitle"]))
assert all(it.get("rank") is None for it in tam), "month-by-month should be rank-less"
sf = mm["artists_stuck_faded"]
print("  artists_stuck_faded:", sf.get("headline"), "| caption:", sf.get("caption"))
seas = mm["seasonal_soundtrack"]["items"]
print("  seasonal_soundtrack:", [(s["title"], s["subtitle"]) for s in seas])
anniv = mm["listening_anniversary"]
print("  listening_anniversary: %s years | %s" % (anniv["hero"]["value"], anniv.get("footnote")))
assert anniv["hero"]["value"] > 0, "anniversary years should be > 0"
json.dumps(mim)

# Gating: Music in Motion must REJECT non-1y windows.
try:
    build_journey("2y", category="music_in_motion")
    raise SystemExit("FAIL: music_in_motion should reject the 2y window")
except ValueError as e:
    print("\n  gating OK (2y rejected):", e)

# A COMPLETE calendar year is allowed; a partial current year is not (data ends 2026-05).
full_year = build_journey("year-2025", category="music_in_motion")
assert len(full_year["slides"]) == 7, "a complete calendar year should be allowed"
print("  full-year OK (year-2025 allowed):", len(full_year["slides"]), "slides")
try:
    build_journey("year-2026", category="music_in_motion")
    raise SystemExit("FAIL: partial current year should be rejected")
except ValueError as e:
    print("  partial-year gating OK (year-2026 rejected):", e)

# Min-span guard: a window shorter than 3 months must be rejected.
try:
    build_journey("custom", start="2026-04-01", end="2026-04-20")
    raise SystemExit("FAIL: <3-month window should be rejected")
except ValueError as e:
    print("  min-span OK (<3mo rejected):", e)

# Unknown category -> empty slides (defensive)
unknown = build_journey(WIN, category="does_not_exist")
assert unknown["slides"] == []

print("\nALL GOOD")
