/* ============================================================
   Renderer registry — keyed by a slide's `kind`.
   THIS IS THE FRONTEND EXTENSION POINT.

   To add a slide kind: write `RENDERERS["my_kind"] = (data) => ({ node, onEnter })`.
   Many backend slides can share one kind (e.g. top_artists/tracks/albums all
   use "top_list"). `node` is the slide's content element; optional `onEnter()`
   runs each time the slide becomes visible (use it for count-ups / bar fills).
   ============================================================ */

export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "html") node.innerHTML = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) node.setAttribute(k, v);
  }
  for (const c of [].concat(children)) {
    if (c == null) continue;
    node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return node;
}

export function fmtNum(n) {
  if (n == null || Number.isNaN(n)) return "0";
  const num = Number(n);
  if (Number.isInteger(num)) return num.toLocaleString("en-US");
  return num.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

function animateValue(node, to, { duration = 1100, format = fmtNum } = {}) {
  const target = Number(to) || 0;
  const start = performance.now();
  function frame(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3); // easeOutCubic
    node.textContent = format(target * eased);
    if (t < 1) requestAnimationFrame(frame);
    else node.textContent = format(target);
  }
  requestAnimationFrame(frame);
}

// "Nice" round y-axis ticks from 0 up toward max (e.g. max 195 -> [0,50,100,150]).
// Returns ticks 0, step, 2·step, … up to the FIRST tick >= max (a "nice" ceiling),
// so the top tick always sits at or above the data peak — the y-axis includes the max.
function niceTicks(max, count = 4) {
  const m = Number(max) || 1;
  const raw = m / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const r = raw / mag;
  const step = (r < 1.5 ? 1 : r < 3 ? 2 : r < 7 ? 5 : 10) * mag;
  const top = Math.ceil(m / step - 1e-9) * step;   // smallest multiple of step that is >= max
  const ticks = [];
  for (let v = 0; v <= top + 1e-9 && ticks.length < 20; v += step) ticks.push(Math.round(v * 100) / 100);
  return ticks.length ? ticks : [0];
}

export const RENDERERS = {};

// --- Slide kind: stat  (the reusable "big number" slide) --------------------
// Used by Year in Numbers and the other By-The-Numbers slides. data shape:
//   { hero: {label, value, unit, suffix?},   // numeric value counts up; suffix e.g. "%"
//     stats?: [{label, value}],              // optional 2-col grid (numbers count up)
//     bar?:   {pct},                         // optional thin progress bar (0-100)
//     footnote? }
RENDERERS.stat = (data) => {
  const hero = data.hero || {};
  const children = [];
  const heroAnims = [];  // [node, value, formatFn] — animated on enter

  if (hero.label) children.push(el("div", { class: "hero-label reveal", text: hero.label }));

  if (Array.isArray(data.hero_stack) && data.hero_stack.length) {
    // Stacked big numbers, one figure per line (e.g. minutes / hours / days).
    children.push(el("div", { class: "hero-stack reveal" }, data.hero_stack.map((line) => {
      const numeric = typeof line.value === "number";
      const num = el("div", { class: "hero-num", text: numeric ? "0" : (line.value != null ? String(line.value) : "") });
      if (numeric) heroAnims.push([num, line.value, fmtNum]);
      return el("div", { class: "hero-stack-row" }, [
        num,
        line.unit ? el("div", { class: "hero-stack-unit", text: line.unit }) : null,
      ]);
    })));
  } else {
    const heroNumeric = typeof hero.value === "number";
    const heroSuffix = hero.suffix || "";
    const heroNum = el("div", {
      class: "hero-num",
      text: heroNumeric ? "0" + heroSuffix : (hero.value != null ? String(hero.value) : ""),
    });
    children.push(el("div", { class: "reveal" }, [heroNum]));
    if (hero.unit) children.push(el("div", { class: "hero-unit reveal", text: hero.unit }));
    if (heroNumeric) heroAnims.push([heroNum, hero.value, (n) => fmtNum(n) + heroSuffix]);
  }

  let barFill = null;
  if (data.bar) {
    barFill = el("div", { class: "fill" });
    children.push(el("div", { class: "bars reveal", style: "margin-top: 20px" }, [
      el("div", { class: "bar" }, [el("div", { class: "track" }, [barFill])]),
    ]));
  }

  const statValues = [];
  if (data.stats && data.stats.length) {
    children.push(el("div", { class: "stat-grid reveal" }, data.stats.map((s) => {
      const numeric = typeof s.value === "number";
      const v = el("div", { class: "v", text: numeric ? "0" : (s.value != null ? String(s.value) : "") });
      if (numeric) statValues.push([v, s.value]);
      return el("div", { class: "stat" }, [v, el("div", { class: "l", text: s.label })]);
    })));
  }

  // footnote may be a string (one line) or an array of strings (stacked lines).
  if (data.footnote) {
    const lines = Array.isArray(data.footnote) ? data.footnote : [data.footnote];
    lines.forEach((t) => children.push(el("div", { class: "footnote reveal", text: t })));
  }

  return {
    node: el("div", {}, children),
    onEnter() {
      heroAnims.forEach(([node, val, format]) => animateValue(node, val, { format }));
      statValues.forEach(([v, val]) => animateValue(v, val, { duration: 900 }));
      if (barFill) {
        const pct = Math.max(0, Math.min(100, Number(data.bar.pct) || 0));
        requestAnimationFrame(() => { barFill.style.width = pct + "%"; });
      }
    },
  };
};

// --- Slide kind: top_list  (rankings AND chronological timelines) -----------
// items: [{rank?, section?, title, subtitle?, footnote?, metric, metric_unit?}]
// Omit `rank` for a non-ranked list (e.g. a month-by-month timeline).
// `section` inserts a small header before the first item of each new section
// (e.g. mirrored "sunniest" / "bluest" lists in one slide).
// Optional: data.metric_label ("ranked by …") and data.caption (free line).
RENDERERS.top_list = (data) => {
  const rows = [];
  let lastSection = null;
  (data.items || []).forEach((it) => {
    if (it.section && it.section !== lastSection) {
      rows.push(el("div", { class: "list-section reveal", text: it.section }));
      lastSection = it.section;
    }
    rows.push(el("div", { class: "top-row reveal" + (it.rank === 1 ? " first" : "") }, [
      it.rank ? el("div", { class: "rank", text: "#" + it.rank }) : null,
      el("div", { class: "body" }, [
        el("div", { class: "t", title: it.title || "", text: it.title || "Unknown" }),
        it.subtitle ? el("div", { class: "s", text: it.subtitle }) : null,
        it.footnote ? el("div", { class: "f", text: it.footnote }) : null,
      ]),
      el("div", { class: "metric" }, [
        el("span", { class: "mv", text: it.metric ?? "" }),
        it.metric_unit ? el("span", { class: "mu", text: it.metric_unit }) : null,
      ]),
    ]));
  });

  const node = el("div", {}, [
    el("div", { class: "headline reveal", text: data.headline || "" }),
    el("div", { class: "top-list" }, rows),
    data.metric_label ? el("div", { class: "metric-cap reveal", text: "ranked by " + data.metric_label }) : null,
    data.caption ? el("div", { class: "metric-cap reveal", text: data.caption }) : null,
  ]);
  return { node };
};

// --- Slide kind: bars  (headline + labeled % bars + optional caption pill) --
// Used by How You Listen, Director vs Passenger, Attention Span, Where You Listen.
// data: { headline, bars: [{label, pct}], caption? }
RENDERERS.bars = (data) => {
  const fills = [];
  const bars = el("div", { class: "bars reveal" }, (data.bars || []).map((b) => {
    const fill = el("div", { class: "fill" });
    fills.push([fill, b.pct]);
    return el("div", { class: "bar" }, [
      el("div", { class: "bar-top" }, [
        el("span", { text: b.label }),
        el("span", { text: fmtNum(b.pct) + "%" }),
      ]),
      el("div", { class: "track" }, [fill]),
    ]);
  }));

  const node = el("div", {}, [
    el("div", { class: "headline reveal", text: data.headline || "" }),
    bars,
    data.caption ? el("div", { class: "avg-pill reveal", text: data.caption }) : null,
  ]);

  return {
    node,
    onEnter() {
      requestAnimationFrame(() => fills.forEach(([f, pct]) =>
        (f.style.width = Math.max(0, Math.min(100, Number(pct) || 0)) + "%")));
    },
  };
};

// --- Slide kind: personality  (archetype name + tagline + driving traits) ---
// data: { archetype, tagline, traits: [{label, value} | {label, lines:[...]}], footnote? }
//   A trait with `lines` stacks several equal-size figures (e.g. "63 energy" /
//   "44 mood") above its label. footnote may be a string or an array of lines.
RENDERERS.personality = (data) => {
  const traits = el("div", { class: "stat-grid reveal" }, (data.traits || []).map((t) => {
    const cell = [];
    if (Array.isArray(t.lines)) {
      t.lines.forEach((ln) => cell.push(el("div", { class: "dp-line", text: ln })));
    } else {
      cell.push(el("div", { class: "v", text: t.value != null ? String(t.value) : "" }));
    }
    if (t.label != null) cell.push(el("div", { class: "l", text: t.label }));
    return el("div", { class: "stat" }, cell);
  }));

  const children = [
    el("div", { class: "slide-eyebrow reveal", text: data.eyebrow || "Your listening personality" }),
    el("div", { class: "headline reveal persona-name", text: data.archetype || "—" }),
    data.tagline ? el("div", { class: "slide-sub reveal", text: data.tagline }) : null,
    traits,
  ];
  if (data.footnote) {
    (Array.isArray(data.footnote) ? data.footnote : [data.footnote]).forEach((t) =>
      children.push(el("div", { class: "footnote reveal", text: t })));
  }
  return { node: el("div", {}, children) };
};

// --- Slide kind: when_you_listen --------------------------------------------
RENDERERS.when_you_listen = (data) => {
  const hm = data.heatmap || { day_labels: [], hour_labels: [], matrix: [], max: 1 };
  const max = hm.max || 1;

  // Per-weekday average-hours bars (Mon..Sun); busiest day emphasized.
  const wmax = data.weekday_max_avg || 1;
  const dowFills = [];
  const dowBars = el("div", { class: "dow-bars reveal" }, (data.weekdays || []).map((w) => {
    const target = wmax > 0 ? Math.max(3, (w.avg / wmax) * 100) : 0;
    const fill = el("div", { class: "dow-fill" });
    dowFills.push([fill, target]);
    return el("div", { class: "dow-row" + (w.name === data.busiest_weekday ? " top" : "") }, [
      el("span", { class: "dow-name", text: w.name }),
      el("div", { class: "dow-track" }, [fill]),
      el("span", { class: "dow-val", text: fmtNum(w.avg) + "h" }),
    ]);
  }));

  // Local hour x weekday heatmap.
  const gridChildren = [];
  hm.matrix.forEach((row, r) => {
    gridChildren.push(el("div", { class: "heat-rowlabel", text: hm.day_labels[r] || "" }));
    const cells = row.map((v) => {
      const a = max > 0 ? 0.12 + 0.88 * (v / max) : 0.12;
      // rgba(var(--on), a) inherits the slide's legible foreground colour.
      return el("div", { class: "heat-cell", style: `background: rgba(var(--on), ${v > 0 ? a.toFixed(3) : 0.06})`, title: fmtNum(v) + " h" });
    });
    gridChildren.push(el("div", { class: "heat-cells" }, cells));
  });

  // One peak line; the busiest weekday is already highlighted in the bars below.
  const lines = [];
  if (data.peak_day) lines.push(el("div", { class: "peak-line reveal", html: `Biggest Listening Day: <b>${data.peak_day.date}</b> — ${fmtNum(data.peak_day.hours)} h` }));

  const node = el("div", {}, [
    el("div", { class: "headline reveal", text: data.headline || "" }),
    ...lines,
    el("div", { class: "section-label reveal", text: "Average hours per day of week" }),
    dowBars,
    el("div", { class: "section-label reveal", text: "By hour of day" }),
    el("div", { class: "heatmap reveal" }, gridChildren),
    el("div", { class: "heat-axis reveal" }, [
      el("span", { text: "12a" }), el("span", { text: "6a" }),
      el("span", { text: "12p" }), el("span", { text: "6p" }), el("span", { text: "11p" }),
    ]),
  ]);

  return {
    node,
    onEnter() {
      requestAnimationFrame(() => dowFills.forEach(([f, pct]) => (f.style.width = pct + "%")));
    },
  };
};

// --- Slide kind: trend  (a monthly line/area chart) -------------------------
// data: { points: [{label, value}], peak: {index, label, value}, headline, footnote }
RENDERERS.trend = (data) => {
  const pts = data.points || [];
  const children = [el("div", { class: "headline reveal", text: data.headline || "" })];

  if (pts.length >= 2) {
    const W = 320, H = 120, padX = 8, padT = 12, padB = 10;
    const n = pts.length;
    const dataMax = Math.max(...pts.map((p) => Number(p.value) || 0), 1);
    const yTicks = niceTicks(dataMax);
    // Scale to the TOP tick (>= dataMax) so the peak sits under the top gridline
    // and the y-axis numbers go all the way up to include the highest value.
    const max = yTicks[yTicks.length - 1] || dataMax;
    const X = (i) => padX + (i * (W - 2 * padX)) / (n - 1);
    const Y = (v) => padT + (1 - (Number(v) || 0) / max) * (H - padT - padB);
    const HCSS = 150, vscale = HCSS / H;   // svg CSS height vs viewBox height
    const x0 = X(0).toFixed(1), xN = X(n - 1).toFixed(1), baseY = Y(0).toFixed(1);
    const pairs = pts.map((p, i) => `${X(i).toFixed(1)},${Y(p.value).toFixed(1)}`);
    const line = "M" + pairs.join(" L");
    const area = `M${x0},${baseY} L` + pairs.join(" L") + ` L${xN},${baseY} Z`;
    // non-scaling-stroke keeps every line crisp under the horizontal stretch.
    const stroke = (a) => `stroke="rgba(var(--on),${a})" stroke-width="1" vector-effect="non-scaling-stroke"`;
    let svg = `<svg class="trend-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">`;
    for (const v of yTicks) {  // a faint gridline per y-tick (the v=0 line is the x-axis)
      svg += `<line x1="${padX}" y1="${Y(v).toFixed(1)}" x2="${(W - padX).toFixed(1)}" y2="${Y(v).toFixed(1)}" ${stroke(v === 0 ? 0.4 : 0.12)}/>`;
    }
    svg += `<line x1="${padX}" y1="${padT}" x2="${padX}" y2="${baseY}" ${stroke(0.4)}/>` +   // y-axis
      `<path d="${area}" fill="rgba(var(--on),0.16)" stroke="none"/>` +
      `<path d="${line}" fill="none" stroke="rgba(var(--on),0.92)" stroke-width="2" ` +
      `vector-effect="non-scaling-stroke" stroke-linejoin="round" stroke-linecap="round"/>`;
    if (data.peak) {  // optional peak marker (used by energy-by-hour; year-in-motion omits it)
      const pk = data.peak.index;
      svg += `<circle cx="${X(pk).toFixed(1)}" cy="${Y(pts[pk].value).toFixed(1)}" r="3.2" fill="rgba(var(--on),1)"/>`;
    }
    svg += `</svg>`;

    // Numbered y-axis ticks (HTML, positioned to match the SVG; top tick carries the unit).
    const yaxis = el("div", { class: "trend-yaxis" }, yTicks.map((v, i) =>
      el("div", { class: "trend-ytick", style: `top:${(Y(v) * vscale).toFixed(1)}px`,
                  text: (i === yTicks.length - 1 && data.unit) ? `${fmtNum(v)} ${data.unit}` : fmtNum(v) })));

    const wrap = el("div", { class: "trend-wrap" });
    wrap.innerHTML = svg;

    // X-axis labels: custom ticks (e.g. 5 quarter timestamps) if provided, else start / peak / end.
    const xt = (data.x_ticks && data.x_ticks.length)
      ? data.x_ticks
      : [pts[0].label || "", data.peak ? "▲ " + data.peak.label : "", pts[n - 1].label || ""];
    const xaxis = el("div", { class: "trend-axis" }, xt.map((t) => el("span", { text: t })));

    children.push(el("div", { class: "trend-chart reveal" },
      [yaxis, el("div", { class: "trend-plot" }, [wrap, xaxis])]));
  }

  if (data.footnote) children.push(el("div", { class: "footnote reveal", text: data.footnote }));
  return { node: el("div", {}, children) };
};

// --- Slide kind: radar  (audio "sound profile" spider chart) ----------------
// data: { axes: [{label, value}]  (value 0..1), headline, footnote }
RENDERERS.radar = (data) => {
  const axes = data.axes || [];
  const children = [el("div", { class: "headline reveal", text: data.headline || "" })];

  if (axes.length >= 3) {
    const cx = 120, cy = 120, R = 104, N = axes.length;
    const ang = (i) => -Math.PI / 2 + (i * 2 * Math.PI) / N;
    const pt = (i, v) => [cx + v * R * Math.cos(ang(i)), cy + v * R * Math.sin(ang(i))];
    const clamp = (v) => Math.max(0, Math.min(1, Number(v) || 0));
    const poly = (pts) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

    let svg = `<svg class="radar-svg" viewBox="-48 -18 338 282" xmlns="http://www.w3.org/2000/svg">`;
    for (const r of [0.25, 0.5, 0.75, 1]) {
      svg += `<polygon points="${poly(axes.map((_, i) => pt(i, r)))}" fill="none" stroke="rgba(var(--on),0.16)" stroke-width="1"/>`;
    }
    axes.forEach((_, i) => {
      const [x, y] = pt(i, 1);
      svg += `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(var(--on),0.16)" stroke-width="1"/>`;
    });
    svg += `<polygon points="${poly(axes.map((a, i) => pt(i, clamp(a.value))))}" fill="rgba(var(--on),0.30)" stroke="rgba(var(--on),0.98)" stroke-width="2.6" stroke-linejoin="round"/>`;
    axes.forEach((a, i) => {
      const [x, y] = pt(i, clamp(a.value));
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.4" fill="rgba(var(--on),1)"/>`;
    });
    axes.forEach((a, i) => {
      const [x, y] = pt(i, 1.22);
      const anchor = Math.abs(x - cx) < 6 ? "middle" : x > cx ? "start" : "end";
      svg += `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" dominant-baseline="middle" `
           + `font-size="13" font-weight="800" fill="rgba(var(--on),0.9)">${a.label}</text>`;
    });
    svg += `</svg>`;
    children.push(el("div", { class: "radar-wrap reveal", html: svg }));
  }

  if (data.footnote) children.push(el("div", { class: "footnote reveal", text: data.footnote }));
  return { node: el("div", {}, children) };
};

// --- Slide kind: playlist_perfection  (playlist snapshot) -------------------
// data: { headers: [{value, label}], rows: [{left, name, value, unit}] }
//   headers -> two big counts side by side; rows -> "<left>: <name>" + value/unit.
RENDERERS.playlist_perfection = (data) => {
  const headerVals = [];
  const header = el("div", { class: "stat-grid pl-headers reveal" }, (data.headers || []).map((h) => {
    const numeric = typeof h.value === "number";
    const v = el("div", { class: "v", text: numeric ? "0" : (h.value != null ? String(h.value) : "") });
    if (numeric) headerVals.push([v, h.value]);
    return el("div", { class: "stat" }, [v, el("div", { class: "l", text: h.label })]);
  }));

  const rows = el("div", { class: "top-list reveal", style: "margin-top: 26px" },
    (data.rows || []).map((r) =>
      el("div", { class: "top-row" }, [
        el("div", { class: "body" }, [
          el("div", { class: "t" }, [
            el("span", { class: "pl-label", text: r.left + ": " }),
            r.name || "—",
          ]),
        ]),
        el("div", { class: "metric" }, [
          el("span", { class: "mv", text: r.value != null ? String(r.value) : "" }),
          r.unit ? el("span", { class: "mu", text: r.unit }) : null,
        ]),
      ])));

  return {
    node: el("div", {}, [header, rows]),
    onEnter() { headerVals.forEach(([v, val]) => animateValue(v, val, { duration: 900 })); },
  };
};

// --- Slide kind: outro (synthesized client-side from the journey) -----------
RENDERERS.outro = (data) => {
  const node = el("div", {}, [
    el("div", { class: "slide-eyebrow reveal", text: data.eyebrow || "That's a wrap" }),
    el("div", { class: "headline reveal", text: data.headline || "" }),
    el("div", { class: "outro-grid reveal" }, (data.recap || []).map((r) =>
      el("div", { class: "o-row" }, [
        el("span", { class: "ol", text: r.label }),
        el("span", { class: "ov", text: r.value }),
      ]))),
    el("button", { class: "btn outro-cta reveal", id: "outro-back", text: "← Back to categories" }),
  ]);
  return { node };
};

// --- Fallback for any kind without a renderer (keeps new slides from breaking) -
RENDERERS.__fallback = (data) => ({
  node: el("div", {}, [
    el("div", { class: "headline", text: "Slide" }),
    el("pre", { class: "footnote", style: "white-space:pre-wrap", text: JSON.stringify(data, null, 2) }),
  ]),
});
