/* ============================================================
   App flow:  intro (pick time window)  ->  hub (pick category)  ->  deck (story).
   The deck drives progress fill, auto-advance, and navigation.
   ============================================================ */
import { RENDERERS, el } from "./renderers.js";

const SLIDE_MS = 7000; // auto-advance dwell per slide
const PALETTES = 8;
const LIGHT_PALETTES = new Set([2, 4]); // palettes with light backgrounds (dark --on)

const $ = (sel) => document.querySelector(sel);
const intro = $("#intro");
const hub = $("#hub");
const hubGrid = $("#hub-grid");
const hubWindow = $("#hub-window");
const deckEl = $("#deck");
const slidesEl = $("#slides");
const progressEl = $("#progress");
const overlay = $("#overlay");
const overlayCard = $("#overlay-card");
const windowChip = $("#window-chip");

let meta = null;
let deck = null;
let currentWindow = null; // { params: {window, start?, end?}, label }

// Delegated once: the outro's "Back to categories" button is recreated on every
// deck mount, but this single listener handles them all.
slidesEl.addEventListener("click", (e) => {
  if (e.target && e.target.id === "outro-back") showHub();
});

// ---------------- overlay helpers ----------------
function showLoading(msg = "Building your Wrapped…") {
  overlayCard.innerHTML = "";
  overlayCard.append(el("div", { class: "spinner" }), el("p", { text: msg }));
  overlay.classList.remove("hidden");
}
function showError(msg, onRetry) {
  overlayCard.innerHTML = "";
  overlayCard.append(
    el("h3", { text: "Couldn’t load that" }),
    el("p", { text: msg }),
    el("button", { class: "btn", text: "Try again", onclick: onRetry }),
  );
  overlay.classList.remove("hidden");
}
function hideOverlay() { overlay.classList.add("hidden"); }

// ---------------- data ----------------
async function loadMeta() {
  const res = await fetch("/api/meta");
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}
async function loadJourney(params) {
  const res = await fetch("/api/wrapped?" + new URLSearchParams(params).toString());
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

// ---------------- screens ----------------
function showIntro() {
  deck?.destroy(); deck = null;
  deckEl.classList.add("hidden");
  hub.classList.add("hidden");
  intro.classList.remove("hidden");
}

function showHub() {
  deck?.destroy(); deck = null;
  deckEl.classList.add("hidden");
  intro.classList.add("hidden");
  hubWindow.textContent = currentWindow ? currentWindow.label : "";
  renderHub();
  hub.classList.remove("hidden");
}

// ---------------- intro / window picker ----------------
function buildPicker() {
  const presets = $("#picker-presets");
  const years = $("#picker-years");
  presets.innerHTML = "";
  years.innerHTML = "";

  for (const w of meta.windows) {
    const btn = el("button", {
      class: w.group === "preset" ? "btn" : "btn chip",
      text: w.label,
      onclick: () => chooseWindow({ window: w.id }, w.label, w.start, w.end),
    });
    (w.group === "preset" ? presets : years).append(btn);
  }

  // custom range defaults to the full data span
  $("#custom-start").value = meta.min_date;
  $("#custom-start").min = meta.min_date;
  $("#custom-start").max = meta.max_date;
  $("#custom-end").value = meta.max_date;
  $("#custom-end").min = meta.min_date;
  $("#custom-end").max = meta.max_date;
  $("#custom-go").onclick = () => {
    const start = $("#custom-start").value, end = $("#custom-end").value;
    chooseWindow({ window: "custom", start, end }, `${start} → ${end}`, start, end);
  };

  // The hub's window pill returns to the intro picker to change the time period.
  hubWindow.onclick = () => showIntro();
}

// A window must span at least 3 months (matches the backend guard). We don't
// advertise this in the UI; we only prompt if a too-short window is chosen.
function spanOk(startISO, endISO) {
  if (!startISO || !endISO) return true; // can't tell client-side; backend guards
  let s = new Date(startISO), e = new Date(endISO);
  if (isNaN(s) || isNaN(e)) return true;
  if (e < s) { const t = s; s = e; e = t; }
  // Mirror backend windows.span_months() exactly (month diff with a day-clamp),
  // not Date.setMonth (which overflows at month-ends). ISO dates parse as UTC.
  let months = (e.getUTCFullYear() - s.getUTCFullYear()) * 12 + (e.getUTCMonth() - s.getUTCMonth());
  if (e.getUTCDate() < s.getUTCDate()) months -= 1;
  return months >= 3;
}

function showPickerMessage(msg) {
  const el0 = $("#picker-msg");
  el0.textContent = msg;
  el0.classList.remove("hidden");
}
function hidePickerMessage() {
  $("#picker-msg").classList.add("hidden");
}

function chooseWindow(params, label, startISO, endISO) {
  if (!spanOk(startISO, endISO)) {
    showPickerMessage("Please choose a time period longer than 3 months.");
    return;
  }
  hidePickerMessage();
  currentWindow = { params, label, start: startISO, end: endISO };
  showHub();
}

// ---------------- hub / category grid ----------------
function windowHint(allowed) {
  const labels = (allowed || []).map((id) => {
    const w = (meta.windows || []).find((x) => x.id === id);
    return w ? w.label : id;
  });
  return labels.length ? labels.join(" / ") + " only" : "Unavailable here";
}

// True if the current window is fully backed by data (start >= data min AND
// end <= data max). ISO YYYY-MM-DD strings compare chronologically. Used to lock
// window-gated categories (Music in Motion) for partial spans like the current year.
function windowFullyCovered() {
  const s = currentWindow && currentWindow.start, e = currentWindow && currentWindow.end;
  if (!s || !e || !meta.min_date || !meta.max_date) return true; // can't tell -> backend guards
  return s >= meta.min_date && e <= meta.max_date;
}

function renderHub() {
  hubGrid.innerHTML = "";
  const winId = currentWindow ? currentWindow.params.window : null;
  (meta.categories || []).forEach((c, idx) => {
    let allowed = true;
    if (c.allowed_windows) {
      const typeMatch = c.allowed_windows.some(
        (w) => w === winId || (w.endsWith("*") && (winId || "").startsWith(w.slice(0, -1))));
      // Also require a COMPLETE span (fully covered by data) — locks a partial
      // current year even though it is a year selection.
      allowed = typeMatch && windowFullyCovered();
    }
    const empty = !c.slide_count;
    let badge;
    if (!allowed) badge = c.window_hint || windowHint(c.allowed_windows);
    else if (empty) badge = "Coming soon";
    else badge = `${c.slide_count} insight${c.slide_count > 1 ? "s" : ""}`;

    const cls = `hub-box palette-${idx % PALETTES}`
      + (allowed && empty ? " empty" : "")
      + (allowed ? "" : " locked");
    const box = el("button", {
      class: cls,
      disabled: allowed ? null : "disabled",
      onclick: allowed ? () => openCategory(c.id) : null,
    }, [
      el("div", {}, [
        el("div", { class: "hb-title", text: c.title }),
        el("div", { class: "hb-desc", text: c.description }),
      ]),
      el("div", { class: "hb-count", text: badge }),
    ]);
    hubGrid.append(box);
  });
}

function openCategory(categoryId) {
  start({ ...currentWindow.params, category: categoryId });
}

// ---------------- journey assembly ----------------
function buildCover(journey, empty) {
  return {
    id: "cover",
    kind: "__cover",
    data: {
      category: journey.category ? journey.category.title : "Your Wrapped",
      window: journey.window.label,
      empty,
    },
  };
}

// The closing recap is built from each slide's optional `recap` line, so it
// stays correct per-category and needs no per-slide knowledge here.
function synthesizeOutro(journey) {
  const recap = journey.slides.map((s) => s.data && s.data.recap).filter(Boolean);
  const title = journey.category ? journey.category.title : journey.window.label;
  return {
    id: "outro",
    kind: "outro",
    data: {
      eyebrow: title,
      headline: "That’s a wrap.",
      recap,
    },
  };
}

// ---------------- the Deck ----------------
class Deck {
  constructor(journey) {
    this.window = journey.window;
    this.category = journey.category;
    const slides = journey.slides || [];
    this.empty = slides.length === 0;
    this.items = this.empty
      ? [buildCover(journey, true)]
      : [buildCover(journey, false), ...slides, synthesizeOutro(journey)];
    this.i = 0;
    this.playing = true;
    this.elapsed = 0;
    this.lastTs = null;
    this.raf = null;
    this.slideNodes = [];
    this.enters = [];
  }

  mount() {
    windowChip.textContent = this.category ? this.category.title : this.window.label;
    slidesEl.innerHTML = "";
    progressEl.innerHTML = "";
    this.slideNodes = [];
    this.enters = [];

    this.items.forEach((item, idx) => {
      const slide = el("div", { class: `slide palette-${idx % PALETTES}` });
      if (item.kind === "__cover") {
        slide.append(
          el("div", { class: "slide-eyebrow reveal", text: item.data.window }),
          el("div", { class: "headline reveal", text: item.data.category }),
          el("div", {
            class: "footnote reveal",
            text: item.data.empty
              ? "No insights here yet — more coming soon. Tap ← to go back."
              : "Tap right to continue · tap left to go back",
          }),
        );
        this.enters.push(null);
      } else {
        if (item.title) slide.append(el("div", { class: "slide-eyebrow reveal", text: item.title }));
        if (item.subtitle) slide.append(el("div", { class: "slide-sub reveal", text: item.subtitle }));
        // A registered renderer that throws on unexpected data must not blank
        // the whole deck — fall back to the JSON dump for just that slide.
        const renderer = RENDERERS[item.kind] || RENDERERS.__fallback;
        let built;
        try {
          built = renderer(item.data);
        } catch (err) {
          console.error("renderer failed for slide", item.id, err);
          built = RENDERERS.__fallback(item.data);
        }
        slide.append(built.node);
        this.enters.push(built.onEnter || null);
      }
      slidesEl.append(slide);
      this.slideNodes.push(slide);

      progressEl.append(el("div", { class: "seg" }, [el("i")]));
    });

    this.attachControls();
    this.show(0);
    this.loop();
  }

  _setPlaying(playing) {
    this.playing = playing;
    this._renderPauseIcon();
  }

  _renderPauseIcon() {
    const b = $("#deck-pause");
    if (b) b.textContent = this.playing ? "⏸" : "▶";
  }

  attachControls() {
    $("#deck-back").onclick = () => showHub();
    $("#restart").onclick = () => showIntro();
    $("#deck-pause").onclick = () => this.toggle();

    // Click-to-navigate on the whole deck. Interactive elements keep their own
    // behavior (topbar buttons, outro CTA); clicks on empty slide area go back
    // (left third) or advance (rest).
    this._swiped = false;
    this._click = (e) => {
      if (e.target.closest("button, a, input, label, summary, select")) return;
      if (this._swiped) return; // a swipe already consumed this gesture
      const rect = deckEl.getBoundingClientRect();
      if (e.clientX - rect.left < rect.width * 0.34) this.prev();
      else this.next();
    };
    deckEl.addEventListener("click", this._click);

    this._key = (e) => {
      if (deckEl.classList.contains("hidden")) return;
      if (e.key === "ArrowRight") this.next();
      else if (e.key === "ArrowLeft") this.prev();
      else if (e.key === " ") { e.preventDefault(); this.toggle(); }
      else if (e.key === "Escape") showHub();
    };
    window.addEventListener("keydown", this._key);

    // Touch handling — bound to the deck (an ancestor of all content). A
    // horizontal swipe navigates; a vertical drag scrolls a dense slide and must
    // NOT navigate. Either gesture suppresses the synthetic click.
    let x0 = null, y0 = null;
    this._ts = (e) => { x0 = e.changedTouches[0].clientX; y0 = e.changedTouches[0].clientY; };
    this._te = (e) => {
      if (x0 == null) return;
      const dx = e.changedTouches[0].clientX - x0;
      const dy = e.changedTouches[0].clientY - y0;
      x0 = null;
      if (Math.abs(dy) > 12 && Math.abs(dy) >= Math.abs(dx)) {
        this._swiped = true;
        setTimeout(() => { this._swiped = false; }, 400);
        return;
      }
      if (Math.abs(dx) > 45) {
        this._swiped = true;
        (dx < 0 ? this.next() : this.prev());
        setTimeout(() => { this._swiped = false; }, 400);
      }
    };
    deckEl.addEventListener("touchstart", this._ts, { passive: true });
    deckEl.addEventListener("touchend", this._te, { passive: true });

    this._renderPauseIcon();
  }

  show(i) {
    this.i = Math.max(0, Math.min(this.items.length - 1, i));
    this.elapsed = 0;
    this.slideNodes.forEach((n, idx) => n.classList.toggle("current", idx === this.i));

    // Progress bar lives outside the slide, so it can't inherit --on; toggle a
    // class so its contrast matches the current slide's (light) palette.
    progressEl.classList.toggle("on-light", LIGHT_PALETTES.has(this.i % PALETTES));

    const segs = progressEl.children;
    for (let k = 0; k < segs.length; k++) {
      const bar = segs[k].firstChild;
      segs[k].classList.remove("active", "done");
      if (k < this.i) { segs[k].classList.add("done"); bar.style.width = "100%"; }
      else if (k === this.i) { segs[k].classList.add("active"); bar.style.transition = "none"; bar.style.width = "0%"; }
      else { bar.style.width = "0%"; }
    }

    // Start each slide scrolled to the top (dense slides may overflow).
    const cur = this.slideNodes[this.i];
    if (cur) cur.scrollTop = 0;

    const fn = this.enters[this.i];
    if (fn) {
      try { fn(); } catch (err) { console.error("onEnter failed", err); }
    }
  }

  // A slide that overflows shouldn't auto-advance until the user has scrolled to
  // the bottom — otherwise content below the fold is skipped unseen.
  _hasUnseenOverflow() {
    const node = this.slideNodes[this.i];
    if (!node) return false;
    if (node.scrollHeight - node.clientHeight <= 8) return false; // fits
    return node.scrollTop + node.clientHeight < node.scrollHeight - 12; // not at bottom
  }

  next() { if (this.i < this.items.length - 1) this.show(this.i + 1); else this.show(this.i); }
  prev() { if (this.i > 0) this.show(this.i - 1); }
  toggle() {
    // If resuming on a slide whose dwell already fully elapsed (e.g. the last
    // slide after autoplay stopped), restart its timer — otherwise the very next
    // frame would re-trigger the end branch and instantly re-pause.
    if (!this.playing && this.elapsed >= SLIDE_MS) this.elapsed = 0;
    this._setPlaying(!this.playing);
  }

  loop() {
    const step = (ts) => {
      if (this.lastTs == null) this.lastTs = ts;
      const dt = ts - this.lastTs;
      this.lastTs = ts;
      if (this.playing && !this._hasUnseenOverflow()) {
        this.elapsed += dt;
        const pct = Math.min(100, (this.elapsed / SLIDE_MS) * 100);
        const activeBar = progressEl.children[this.i]?.firstChild;
        if (activeBar) activeBar.style.width = pct + "%";
        if (this.elapsed >= SLIDE_MS) {
          if (this.i < this.items.length - 1) this.next();
          else { this._setPlaying(false); } // stop on the last slide
        }
      }
      this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  destroy() {
    if (this.raf) cancelAnimationFrame(this.raf);
    window.removeEventListener("keydown", this._key);
    deckEl.removeEventListener("click", this._click);
    deckEl.removeEventListener("touchstart", this._ts);
    deckEl.removeEventListener("touchend", this._te);
  }
}

// ---------------- flow ----------------
async function start(params) {
  showLoading("Tuning…");
  try {
    const journey = await loadJourney(params);
    deck?.destroy();
    deck = new Deck(journey); // handles empty categories internally
    intro.classList.add("hidden");
    hub.classList.add("hidden");
    deckEl.classList.remove("hidden");
    deck.mount();
    hideOverlay();
  } catch (err) {
    showError(String(err.message || err), () => start(params));
  }
}

async function boot() {
  showLoading("Loading your history…");
  try {
    meta = await loadMeta();
    buildPicker();
    hideOverlay();
  } catch (err) {
    showError("Could not reach the data warehouse. " + String(err.message || err), boot);
  }
}

boot();
