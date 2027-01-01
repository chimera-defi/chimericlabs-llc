/* The swarm map. Reads window.FLOW (docs/SCHEMA.md): you on top, groups of agents in the middle,
   the channels they share at the bottom. layout.js places the groups and bends the lines. Lines and
   labels are SVG; dots, glows and moving pulses are one canvas between them. Colours come from CSS. */
// Idle pacing: full speed for the first 20 s, then slow drift; nothing off screen or in a hidden tab.
function mapPace(idle, base, visible) {
  "use strict";
  if (!visible) return { every: 0, rate: 0 };
  if (idle < 20000) return { every: base, rate: 1 };
  return { every: base * 8, rate: 0.125 };
}
function initMap() {
  "use strict";
  const F = window.FLOW, $ = function (id) { return document.getElementById(id); };
  if (!F || !F.views) return;
  const Lay = window.MapLayout, TAU = 6.2832;
  const esc = function (s) { return String(s).replace(/[&<>"]/g, (c) => { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); };
  const fmt = function (n) { return Number(n).toLocaleString("en-US"); };
  const sum = function (a) { return a.reduce((x, y) => { return x + y; }, 0); };
  const clamp = function (v, lo, hi) { return Math.max(lo, Math.min(hi, v)); };
  function svg(html) { const g = document.createElementNS("http://www.w3.org/2000/svg", "g"); g.innerHTML = html; return g; }

  const DOT = 20, BUS = 262;                        // runs and jobs per dot; where the bus stands on a wide map, its other ends left of it
  // Left to right, so that the busiest lines cross least: messages, files and tools, work handed on.
  const ORDER = ["bus", "crss", "peer", "ledger", "memory", "mcp", "agents", "queue"];
  F.channels.sort((a, b) => { return ORDER.indexOf(a.key) - ORDER.indexOf(b.key); });
  // a phone's floor has room for a word under each channel
  const SHORT = { bus: "Bus", crss: "crss send", peer: "Direct", ledger: "Task lists", memory: "Memory", mcp: "Tools", agents: "Subagents", queue: "Job queue" };
  const TONES = ["lead", "sub", "script", "codex", "deepseek", "queue"];
  // Remainders, not projects: the repository view keeps these after every named repository.
  const CATCH_ALL = { home: 1, tail: 1, general: 1, queue: 1, oneshot: 1, "x-unknown": 1, "x-several": 1, "x-arena": 1, "x-memory": 1 };
  const remainder = function (key) { return CATCH_ALL[key] === 1 ? 1 : 0; };
  const toneOf = function (kind) { return kind === "q-deepseek" ? 4 : kind.slice(0, 2) === "q-" ? 5 : TONES.indexOf(kind); };
  const wrap = $("map"), canvas = $("dots"), ctx = canvas.getContext("2d"), nodeSvg = $("nodes"), panel = $("panel"), chanKey = $("chan-key");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  let viewKey = "team", period = 0, focus = null, picked = null, paused = calm.matches, putBack = false;
  // narrow: a phone. wide: the legend and the panel stand in a column beside the map, the bus's other ends inside it.
  let W = 0, H = 0, mode = "", narrow = false, wide = false, stacked = false, stagger = false, legend = false, family = "";
  let scene = null, scenes = {}, places = {}, frames = null, color = {}, haze = 0;

  // ---- one dot per DOT agents; each keeps its team, kind, job type, repository and period in every view ----
  const dots = [], PARTS = [0, 1, 2];                // 0 = before 12-05, then the two periods
  function buildDots() {
    const rows = F.cells.slice().sort((a, b) => { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : toneOf(a[1]) - toneOf(b[1]); });
    const share = rows.map((c) => { const n = c[3]; return [n[0] - n[1] - n[2], n[1], n[2]].map((x) => { return x / DOT; }); });
    const rand = Lay.rng(7);
    dotsPer(rows, share).forEach((n, part) => {
      rows.forEach((c, i) => {
        for (let k = 0; k < n[i]; k++) {
          dots.push({ team: c[0], kind: c[1], job: c[2], repo: c[4], tone: toneOf(c[1]), part: part, phase: rand() * TAU, pace: 0.5 + rand() * 0.7,
            big: 0.78 + rand() * 0.44, late: rand() * 0.3, bow: (rand() - 0.5) * 0.36, x: 0, y: 0, a: 0, fx: 0, fy: 0, fa: 0, ta: 0, g: null, spot: null });
        }
      });
    });
  }
  buildDots();
  // Dots for each part and row. Rounding row by row would leave a group of another view a dozen dots out, so
  // single dots then change rows until each group has its number, in every view and period, to about one dot.
  function dotsPer(rows, share) {
    let ids = {}, over = [], weight = [], carry = 0.5;
    const n = PARTS.map((p) => { return rows.map((c, i) => { carry += share[i][p]; const whole = Math.floor(carry); carry -= whole; return whole; }); });
    function count(key, w) { if (ids[key] === undefined) { ids[key] = over.length; over.push(0); weight.push(w); } return ids[key]; }
    const live = PARTS.map((p) => {            // the rows with agents in this part, and what a dot there counts towards
      return rows.map((c, i) => {
        if (!(share[i][p] > 0)) return null;
        const adds = [count("row" + i + "," + p, 0.4)], tone = "," + toneOf(c[1]);
        [0, 1, 2, 4].forEach((col) => {
          const key = col + c[col];
          adds.push(count(key, 1), count(key + tone, 0.4));
          if (p) adds.push(count(p + "," + key, 1), count(p + "," + key + tone, 0.4));
        });
        adds.forEach((id) => { over[id] += n[p][i] - share[i][p]; });
        return { i: i, adds: adds };
      }).filter(Boolean);
    });
    function move(p, r, by) { n[p][r.i] += by; r.adds.forEach((id) => { over[id] += by; }); }
    function best(p, by) {                         // the row where one dot more, or one fewer, does most good
      let top = { good: -Infinity };
      live[p].forEach((r) => {
        if (by < 0 && !n[p][r.i]) return;
        let good = 0;
        for (let k = 0; k < r.adds.length; k++) good -= weight[r.adds[k]] * (2 * by * over[r.adds[k]] + 1);
        if (good > top.good) top = { good: good, row: r };
      });
      return top;
    }
    for (let moved = true; moved;) {
      moved = false;
      PARTS.forEach((p) => {
        const from = best(p, -1);
        if (!from.row) return;
        move(p, from.row, -1);
        const to = best(p, 1);
        if (from.good + to.good > 1e-6) { move(p, to.row, 1); moved = true; } else move(p, from.row, 1);
      });
    }
    return n;
  }

  // ---- groups of the current view, smallest folded into one ----
  function at(slots) { return slots ? slots[period] : 0; }
  function first(slots) { return slots ? slots[0] : 0; }
  function viewOf(key) { return F.views.filter((v) => { return v.key === key; })[0]; }
  function channel(key) { return F.channels.filter((c) => { return c.key === key; })[0]; }
  function link(node, ch) { const c = node.channels[ch] || {}; return { out: at(c.out), in: at(c.in), n: at(c.out) + at(c.in) }; }
  function plus(a, b) { return (a || [0, 0, 0]).map((v, i) => { return v + (b ? b[i] : 0); }); }
  function merge(key, label, list) {
    const node = { agents: null, you: null, clicked: null, unknown: null, channels: {} };
    list.forEach((g) => {
      ["agents", "you", "clicked", "unknown"].forEach((f) => { node[f] = plus(node[f], g.node[f]); });
      Object.keys(g.node.channels).forEach((c) => {
        const from = g.node.channels[c], to = node.channels[c] || (node.channels[c] = {});
        ["out", "in"].forEach((d) => { if (from[d]) to[d] = plus(to[d], from[d]); });
        Object.keys(from.parts || {}).forEach((p) => { to.parts = to.parts || {}; to.parts[p] = plus(to.parts[p], from.parts[p]); });
      });
    });
    node.swarms = [0, 1, 2].map((i) => { return list.map((g) => { return [g.label, g.node.agents[i]]; }); });
    return { key: key, label: label, node: node, keys: [].concat.apply([], list.map((g) => { return g.keys; })), many: true };
  }
  // The same groups in every period, so nothing moves when the period changes.
  function groupsOf(view, whole) {             // whole: without the folds a narrow map needs to fit
    const bySize = function (a, b) { return remainder(a.key) - remainder(b.key) || first(b.node.agents) - first(a.node.agents); };
    let list = view.nodes.map((n) => { return { key: n.key, label: n.label, node: n, keys: [n.key] }; }).filter((g) => { return first(g.node.agents); }).sort(bySize);
    function fold(key, label, test) {
      const some = list.filter(test);
      if (some.length > 1) list = list.filter((g) => { return some.indexOf(g) < 0; }).concat(merge(key, label, some)).sort(bySize);
    }
    // One cluster for the research projects; the panel lists each. 34 separate teams leave no room for their names.
    if (view.key === "team") fold("research", "Research", (g) => { return g.key === "research" || g.key === "research-land" || g.key.slice(0, 3) === "rp-"; });
    if (stagger && !whole) {
      fold("loose", "Outside any team", (g) => { return ["oneshot", "queue", "general"].indexOf(g.key) >= 0; });
      const named = list.filter((g) => { return g.key !== "tail" && !remainder(g.key); });
      if (named.length > 11) {
        const what = view.key === "repo" ? "repositories" : "teams";
        fold("tail", "Other " + what + ", grouped to fit", (g) => { return g.key === "tail" || !remainder(g.key) && named.indexOf(g) > 8; });
        list.forEach((g) => { if (g.key === "tail" && g.many) g.node.about = "These " + what + " are grouped only because this screen is narrow."; });
      }
    }
    list.forEach((g) => { g.faint = g.key.slice(0, 2) === "x-"; });
    return list;
  }

  // ---- text ----
  const meter = document.createElement("canvas").getContext("2d");
  function textWidth(s, size, strong) { meter.font = (strong ? "700 " : "400 ") + size + "px " + family; return meter.measureText(s).width; }
  function wrapText(s, max, size) {
    let bits = [], tight = max;                    // a word too long for a line breaks at its hyphens, no scrap left over
    s.split(" ").forEach((w) => {
      (textWidth(w, size, true) > max ? w.match(/[^-]+-?(?:[^-]{1,3}$)?/g) || [w] : [w]).forEach((b, i) => { bits.push([i || !bits.length ? "" : " ", b]); });
    });
    function fit(max) {
      const lines = [""];
      bits.forEach((b) => {
        const last = lines[lines.length - 1];
        if (last && textWidth(last + b[0] + b[1], size, true) > max) lines.push(b[1]); else lines[lines.length - 1] = last + b[0] + b[1];
      });
      return lines;
    }
    let lines = fit(max), next = lines;            // even lines: as narrow as the same number of them allows
    while (lines.length > 1 && next.length === lines.length && tight > 40) { lines = next; next = fit(tight -= 6); }
    return lines;
  }

  // ---- layout ----
  // What is linked, how wide, and which lines show before anything is picked:
  // your busiest teams, each channel's busiest team, then the next busiest, and faintly each other group's main one.
  // Both windows share one width scale, so their lines compare.
  function linesOf(groups, chans) {
    let lines = [], max = 1;
    channel("bus").outside.forEach((o) => { const n = plus(o.out || [0, 0, 0], o.in); max = Math.max(max, period ? Math.max(n[1], n[2]) : n[0]); });
    groups.forEach((g) => {
      const add = function (l, slots) { l.g = g; l.n = at(slots); max = Math.max(max, period ? Math.max(slots[1], slots[2]) : slots[0]); if (l.n) lines.push(l); };
      add({ from: "you", to: g.key }, g.node.you);
      chans.forEach((ch) => {
        const c = g.node.channels[ch.key] || {};
        add({ from: g.key, to: "ch:" + ch.key, ch: ch, up: at(c.in) / (at(c.in) + at(c.out)) }, plus(c.out || [0, 0, 0], c.in));
      });
    });
    lines.sort((a, b) => { return b.n - a.n; });
    let seen = {}, left = 8;
    const mine = lines.filter((l) => { return !l.ch; }), theirs = lines.filter((l) => { return l.ch; });
    lines.forEach((l) => { l.w = Math.max(1, (narrow ? 5 : 8) * Math.pow(l.n / max, 0.6)); });
    mine.slice(0, narrow ? 4 : 6).forEach((l) => { l.main = true; });
    theirs.forEach((l) => { if (!seen[l.to]) { seen[l.to] = l.main = true; left--; } });
    theirs.forEach((l) => { if (!l.main && left > 0) { l.main = true; left--; } });
    groups.forEach((g) => {
      const own = theirs.filter((l) => { return l.g === g; });
      if (own.length && !own.some((l) => { return l.main; })) own[0].main = own[0].quiet = true;
    });
    lines.max = max;
    return lines;
  }
  function inPeriod(p, f) { const was = period; period = p; try { return f(); } finally { period = was; } }

  // You, the channels, and the boxes that lines and groups keep off: the same in every view and period.
  function frame() {
    if (frames) return frames;
    const n = F.channels.length, y = H - (stagger ? 108 : wide ? 116 : 100), r = narrow ? 13 : 22, far = 1e4, edge = narrow ? 10 : 24;
    const step = wide ? (W - BUS) / (n - 0.5) : W / n, you = { x: W / 2, y: narrow ? 26 : 40, r: narrow ? 22 : 27 };
    const chans = F.channels.map((c, i) => { return { key: c.key, data: c, x: wide ? BUS + i * step : (i + 0.5) * step, y: y }; });
    const wall = function (x0, y0, x1, y1, more) { return Object.assign({ x0: x0, y0: y0, x1: x1, y1: y1 }, more); };
    const blocks = [wall(-far, -far, edge - 2, far), wall(W - edge + 2, -far, far, far), wall(-far, -far, far, 4), wall(-far, y + 3, far, far), wall(you.x + you.r + 4, you.y - 20, you.x + (narrow ? 166 : 220), you.y + 20)];
    chans.forEach((c) => { blocks.push(wall(c.x - r - 8, y - r - (narrow ? 6 : 12), c.x + r + 8, y + r, { to: "ch:" + c.key })); });
    if (wide) blocks.push(wall(-far, y - 112, chans[0].x - 66, far, { solid: true }));
    return (frames = { you: you, chans: chans, blocks: blocks, top: r, step: step, box: { x0: edge, x1: W - edge, y0: you.y + you.r + (narrow ? 18 : 26), y1: y - (narrow ? 30 : 46) } });
  }
  function ends(l) {                               // where a line starts and stops
    const g = l.g, you = frame().you;
    return l.ch ? { x0: g.x, y0: g.y, x1: l.ch.x, y1: l.ch.y, w: l.w, to: l.to, down: true } : { x0: you.x, y0: you.y + you.r, x1: g.labelX, y1: g.y0 - 1, w: l.w, to: l.to };
  }

  // One place per group, view and size: chosen for the full fleet and every line any period shows.
  // Found in slices, so nothing on the page waits: gives it ms more, and returns null until it is done.
  function placed(view, ms) {
    const id = [view.key, W, H].join(":"), job = places[id] || (places[id] = { run: placing(view), got: null }), end = performance.now() + ms;
    const turn = function () { return job.run.next().value; };
    while (!job.got && performance.now() < end) job.got = inPeriod(0, turn) || null;
    return job.got;
  }
  // Most windows are close to one whose places are stored: those are brought to its size and settled, which takes
  // a moment. Without them, or where that leaves a crowd, the best of five tries from nothing takes a second or two.
  function* placing(view, tries) {
    let f = frame(), box = f.box, groups = groupsOf(view), index = {}, need = {}, area = 900, pad = narrow ? 7 : 14;
    groups.forEach((g, i) => { measure(g, groups); g.n = 0; g.keys.forEach((k) => { index[k] = i; }); });
    dots.forEach((d) => { groups[index[d[view.key]]].n++; });
    [0, 1, 2].forEach((p) => {
      inPeriod(p, () => {
        linesOf(groups, f.chans).forEach((l) => {
          const k = l.g.key + ">" + l.to, much = l.quiet ? 0.5 : l.main ? 1 + l.w / 4 : l.n > 0.05 * totalOf(l) ? 0.2 : 0, was = need[k];
          if (much && !(was && was.need >= much)) need[k] = { g: groups.indexOf(l.g), down: !!l.ch, to: l.to, w: l.w, need: much, seen: was ? was.seen : l.main && !l.quiet && !p ? 1 : 0.35, x: l.ch ? l.ch.x : f.you.x, y: l.ch ? l.ch.y : f.you.y + f.you.r };
        });
      });
    });
    const lines = Object.keys(need).map((k) => { return need[k]; });
    const room = (box.x1 - box.x0) * (box.y1 - box.y0) - sum(f.blocks.filter((b) => { return b.solid; }).map((b) => {
      return Math.max(0, Math.min(b.x1, box.x1) - Math.max(b.x0, box.x0)) * Math.max(0, Math.min(b.y1, box.y1) - Math.max(b.y0, box.y0));
    }));
    function filled() { return sum(groups.map((g) => { const r = radius(g.n, area) * Lay.ROUND + pad / 2; return Math.PI * r * r + (g.lw + pad) * (g.lh + pad / 2); })); }
    function go(seed, area, from, score) { return Lay.place(groups, lines, f.blocks, box, { seed: seed, area: area, from: from, pad: pad, radius: radius, score: score, turns: Math.min(3600, 900 + 54 * lines.length), size: { w: W, h: H } }); }
    let best = null, near = tries ? [] : stored(view, groups).slice(0, 3);
    while (near.length && (!best || best.crowd > pad)) { const old = near.shift(); best = old.exact ? old : yield* go(13, old.area, old.at); }
    if (!best || best.crowd > pad) {
      best = null;
      while (area > 1 && filled() > room / 2) area *= 0.97;
      const warm = tries ? 12 : 0;
      for (let i = 0; i < (tries || 5); i++) { const got = best && i >= warm ? yield* go(13 + i, best.area, best.at, true) : yield* go(13 + i, area); if (!best || got.cost < best.cost) best = got; }
    }
    return { area: best.area, at: groups.reduce((o, g, i) => { o[g.key] = best.at[i]; return o; }, {}) };
  }
  // The places of data/places.js for windows of this kind, nearest size first, stretched to this one.
  function stored(view, groups) {
    const P = window.PLACES || { sizes: [] }, box = frame().box, w = box.x1 - box.x0, h = box.y1 - box.y0, far = function (p) { return Math.abs(Math.log(p.w / W)) + Math.abs(Math.log(p.h / H)); };
    return P.sizes.filter((p) => { const v = p.views && p.views[view.key]; return p.mode === mode && v && v.at && groups.every((g) => { return v.at[g.key]; }); }).sort((a, b) => { return far(a) - far(b); }).map((p) => {
      const v = p.views[view.key], sx = w / (w - W + p.w), sy = h / (h - H + p.h);   // the margins are the same in both
      return { exact: narrow && !far(p) && P.as_of === F.as_of, area: v.area * sx * sy, at: groups.map((g) => { const a = v.at[g.key]; return [box.x0 + (a[0] - box.x0) * sx, box.y0 + (a[1] - box.y0) * sy]; }) };
    });
  }
  // For places.html: the best of so many tries, for every view at this window's size.
  window.MapPlaces = function (tries) {
    return scene && { mode: mode, w: W, h: H, views: F.views.reduce((all, view) => {
      let run = placing(view, tries), got;
      do got = inPeriod(0, () => { return run.next(); }); while (!got.done);
      all[view.key] = got.value; return all;
    }, {}) };
  };
  function radius(n, area) { return Math.max(narrow ? 7 : 12, Math.sqrt(n * area / Math.PI)); }
  function measure(g, all) {
    g.size = narrow ? 12.5 : 13 + Math.round(3 * Math.sqrt(first(g.node.agents) / first(all[0].node.agents)));
    g.line = Math.round(g.size * 1.32);
    g.text = wrapText(g.label, narrow ? 92 : 11 * g.size, g.size);
    g.lw = Math.max.apply(null, g.text.map((s) => { return textWidth(s, g.size, true); }).concat(textWidth(narrow ? "0,000" : "0,000 messages", 12))) + 8;
    g.lh = g.text.length * g.line + (narrow ? 18 : 34);
  }
  function totalOf(l) { return l.ch ? at(l.ch.data.out) + at(l.ch.data.in) : at(F.you.you); }

  function build() {
    const id = [viewKey, period, W, H].join(":");
    if (scenes[id]) return scenes[id];
    const view = viewOf(viewKey), spot = placed(view, Infinity), f = frame(), s = { view: view, groups: groupsOf(view), byKey: {}, step: Math.sqrt(spot.area), labels: null, strokes: svg("") };
    s.groups.forEach((g, i) => { g.i = i; g.dots = []; g.jobs = tally(g, "job"); g.k = 1; g.keys.forEach((k) => { s.byKey[k] = g; }); });
    s.home = function (d) { return s.byKey[d[view.key]]; };
    dots.forEach((d) => { if (!period || d.part === period) s.home(d).dots.push(d); });
    s.spots = new Map();
    s.groups.forEach((g, i) => {
      measure(g, s.groups); g.r = radius(g.dots.length, spot.area); g.spin = (i % 2 ? 1 : -1) * 0.012;
      Lay.stand(g, spot.at[g.key][0], spot.at[g.key][1]);
      cloud(g, s, Lay.rng(i * 97 + 5));
    });
    Lay.separateLabels(s.groups, f.box, f.blocks);
    s.wider = s.groups.map((g) => {            // with a count and its unit under the name, which on a phone can be wider than the name
      const half = Math.max(g.lw, textWidth("0,000 messages", 12) + 8) / 2, x = clamp(g.labelX, half, W - half);
      return Object.assign({}, g, { x0: Math.min(g.x0, x - half), x1: Math.max(g.x1, x + half) });
    });
    s.lines = linesOf(s.groups, f.chans);
    s.main = s.lines.filter((l) => { return l.main; });
    s.groups.forEach((g) => { g.gone = !at(g.node.agents) && !s.lines.some((l) => { return l.g === g; }); });
    s.labels = svg(s.groups.map(groupMark).join(""));
    return (scenes[id] = s);
  }
  // Until the groups have their places, the whole fleet is one turning swarm.
  function swarm() {
    const r = Math.min(W * 0.4, H * 0.3), g = { i: 0, x: W / 2, y: H * 0.47, r: r, k: 1, lit: true, spin: 0.12, dots: dots.filter((d) => { return !period || d.part === period; }) };
    const s = { groups: [g], lines: [], main: [], spots: new Map(), step: r * Math.sqrt(Math.PI / dots.length), home: function () { return g; } };
    cloud(g, s, Lay.rng(5));
    return s;
  }
  // The way of a line past every label. One shown for a pick also keeps off its longer counts, where there is room.
  function way(e, own, others, main, round) {
    function go(all) { return Lay.lay(e, all, frame().blocks, own.map((g) => { return all[g.i]; }), others, { w: W, h: H }, round); }
    const got = go(scene.groups), touches = !main && got.p.some((q) => {
      return scene.wider.some((g) => { return q[0] > g.x0 && q[0] < g.x1 && q[1] > g.y1 - 17 && q[1] < g.y1; });
    }), other = touches && go(scene.wider);
    return other && (round ? (other.cut < got.cut || (other.cut === got.cut && other.over <= got.over)) : other.cut <= got.cut) ? other : got;
  }
  // A line is laid when it is first shown.
  function lay(l, others) {
    if (l.p) return;
    const e = ends(l);
    Object.assign(l, e, way(e, [l.g], others.filter((o) => { return o.p && o !== l; }), l.main, !!focus));
    const id = "fade-" + (++made);                     // a channel's line fades in at the edge of its cloud
    const el = svg((l.ch ? '<radialGradient id="' + id + '" gradientUnits="userSpaceOnUse" cx="' + l.g.x + '" cy="' + l.g.y + '" r="' + l.g.r * 1.7 + '"><stop offset=".47" stop-opacity="0"/><stop offset="1"/></radialGradient>' :
      '<linearGradient id="' + id + '" gradientUnits="userSpaceOnUse" x1="' + l.x0 + '" y1="' + l.y0 + '" x2="' + l.x1 + '" y2="' + l.y1 + '"><stop offset="0"/><stop offset="1" stop-opacity=".7"/></linearGradient>') +
      '<path stroke="url(#' + id + ')" stroke-width="' + l.w.toFixed(1) + '" d="' + l.d + '"/>');
    el.setAttribute("class", "asm-line" + (l.ch ? "" : " asm-line--you") + (l.quiet ? " asm-line--quiet" : "") + (l.on ? " is-on" : ""));
    scene.strokes.appendChild(l.el = el);
  }
  let made = 0, layRaf = 0;
  function linesFrom(key) { return scene.lines.filter((l) => { return l.from === key || l.to === key; }); }

  // Uneven round cloud: leads in the middle, then one wedge per agent kind. Places are angle and
  // distance from the hub, because each cloud turns slowly.
  function cloud(g, s, rand) {
    const n = g.dots.length, a = rand() * TAU, b = rand() * TAU, c = rand() * TAU, spots = [], most = g.r * Lay.ROUND - 2;
    for (let i = 0; i < n; i++) {
      const th = i * 2.39996 + rand() * 0.5, lobe = 1 + 0.1 * Math.sin(2 * th + a) + 0.08 * Math.sin(3 * th + b) + 0.05 * Math.sin(5 * th + c);
      let r = g.r * Math.sqrt((i + 0.6) / n) * lobe * (rand() < 0.05 ? 1.12 : 1) + (rand() - 0.5) * s.step * 0.6;
      if (n < 6) r = n < 2 ? 0 : Math.max(r, narrow ? 5 : 9);
      spots.push({ r: clamp(r, 0, most), th: (th - a + 10 * TAU) % TAU });
    }
    let leads = g.dots.filter((d) => { return !d.tone; }), others = g.dots.filter((d) => { return d.tone; });
    if (others.length) leads.forEach((d) => { s.spots.set(d, spots.shift()); }); else others = leads;
    spots.sort((p, q) => { return p.th - q.th; });
    others.sort((p, q) => { return p.tone - q.tone || (p.kind < q.kind ? -1 : p.kind > q.kind ? 1 : 0); });
    others.forEach((d, k) => { s.spots.set(d, spots[k]); });
  }

  // ---- drawing: SVG ----
  function text(cls, x, y, s, more) { return '<text class="' + cls + '" x="' + x + '" y="' + y + '"' + (more || ' text-anchor="middle"') + ">" + esc(s) + "</text>"; }
  function groupMark(g) {
    if (g.gone) return "";                         // nothing in this period; its place stays free
    const x = g.labelX, y = g.y0 + g.line - 2, ring = g.r * Lay.ROUND + 3, spot = '" cx="' + g.x + '" cy="' + g.y + '" r="';
    return '<g class="asm-node' + (at(g.node.agents) ? "" : " is-empty") + (g.faint ? " is-faint" : "") + '" role="button" tabindex="0" data-key="' + g.key + '" aria-label="' + esc(g.label) + ", " + runs(at(g.node.agents)) + '">' +
      '<rect class="asm-label" x="' + g.x0 + '" y="' + g.y0 + '" width="' + g.lw + '" height="' + g.lh + '"/><circle class="asm-hit' + spot + Math.max(narrow ? 22 : 16, ring) + '"/><circle class="asm-ring' + spot + ring + '"/>' +
      (g.dots.length ? "" : '<circle class="asm-tick' + spot + '4"/>') +
      g.text.map((t, k) => { return text("asm-name", x, y + k * g.line, t, ' text-anchor="middle" style="font-size:' + g.size + 'px"'); }).join("") +
      '<text class="asm-count" data-count text-anchor="middle" x="' + x + '" y="' + (y + g.text.length * g.line - 1) + '"></text>' +
      (narrow ? "" : text("asm-count asm-work", x, y + g.text.length * g.line + 16, summary(g, g.lw - 6))) + "</g>";
  }
  function channelMark(c, i) {
    const f = frame(), last = F.channels.length - 1, side = stagger && !i ? "start" : stagger && i === last ? "end" : "middle", slot = f.step;
    const x = side === "start" ? 10 : side === "end" ? W - 10 : c.x, size = narrow ? 12.5 : 14, line = narrow ? 17 : 19, y = c.y + f.top + (narrow ? 14 : 17) + (stagger ? (i % 2) * (narrow ? 46 : 39) : 0);
    const how = ' text-anchor="' + side + '"';
    if (legend) return '<g class="asm-node" role="button" tabindex="0" data-key="ch:' + c.key + '" aria-label="' + esc(c.data.label) + '"><rect class="asm-pad" x="' + (c.x - slot / 2) + '" y="' + (c.y - 24) + '" width="' + slot + '" height="' + (H - c.y + 24) + '"/>' +
      (i % 2 ? '<path class="asm-tick" d="M' + c.x + " " + (c.y + f.top + 1) + "V" + (c.y + f.top + 22) + '"/>' : "") +
      '<circle class="asm-ch" cx="' + c.x + '" cy="' + c.y + '"/>' + text("asm-name", x, c.y + f.top + 16 + (i % 2) * 20, SHORT[c.key] || c.data.label, how + ' style="font-size:12px"') + "</g>";
    const names = wrapText(c.data.label, narrow ? (i ? 80 : 60) : slot * (stagger ? 1.75 : 1) - 10, size), low = y + names.length * line;
    return '<g class="asm-node" role="button" tabindex="0" data-key="ch:' + c.key + '"><rect class="asm-pad" x="' + (i || !wide ? c.x - slot / 2 : 0) + '" y="' + (c.y - (i || !wide ? 24 : 112)) + '" width="' + (i || !wide ? slot : c.x + slot / 2) + '" height="' + (H - c.y + 112) + '"/>' +
      (stagger && i % 2 ? '<path class="asm-tick" d="M' + c.x + " " + (c.y + f.top + 1) + "V" + (y - 13) + '"/>' : "") + (i || !wide ? "" : '<g id="writers"></g>') +
      '<circle class="asm-ch" cx="' + c.x + '" cy="' + c.y + '"/>' + names.map((s, k) => { return text("asm-name", x, y + k * line, s, how + ' style="font-size:' + size + 'px"'); }).join("") +
      [low, low + 14].map((at) => { return '<text class="asm-count" data-count' + how + ' x="' + x + '" y="' + at + '"></text>'; }).join("") + "</g>";
  }
  function drawChannelKey() {
    if (!chanKey) return;
    chanKey.hidden = !legend;
    chanKey.innerHTML = !legend ? "" : F.channels.map((c) => { return '<li class="asm-node asm-key-item" role="button" tabindex="0" data-key="ch:' + c.key + '" aria-label="' + esc(c.label) + '"><span class="asm-key-name">' + esc(c.label) + '</span><span class="asm-key-n" data-count></span></li>'; }).join("");
  }
  // You, the floor and the channels stay where they are; the groups between them come and go with the view.
  function drawFrame() {
    const f = frame(), y = f.you;
    $("floor").setAttribute("d", "M" + f.chans[0].x + " " + f.chans[0].y + "H" + f.chans[f.chans.length - 1].x);
    $("n-you").innerHTML = '<g class="asm-node asm-node--you" role="button" tabindex="0" data-key="you" aria-label="The operator"><circle class="asm-you" cx="' + y.x + '" cy="' + y.y + '" r="' + y.r + '"/>' + '<text class="asm-name" data-you x="' + (y.x + y.r + 10) + '" y="' + (y.y - 9) + '">Operator</text>' +
      [10, 27].map((dy) => { return '<text class="asm-count" data-count x="' + (y.x + y.r + 10) + '" y="' + (y.y + dy) + '"></text>'; }).join("") + "</g>";
    $("n-channels").innerHTML = f.chans.map(channelMark).join("");
    drawChannelKey();
    [$("lines"), nodeSvg].forEach((el) => { el.setAttribute("viewBox", "0 0 " + W + " " + H); });
  }

  // Who else is on the bus. With the groups they add up to all it carries, sent and received. A mailbox that agents
  // of several groups had in turn is one of the shared ones, in the views that part those groups.
  function writers() {
    const both = function (c) { return at(c.out) + at(c.in); };
    return channel("bus").outside.map((o) => { return { label: o.label.replace(/^The operator, from /, ""), n: both(o) }; })
      .concat({ label: "Shared mailboxes", n: both(viewOf(viewKey).unplaced.bus || {}) }).filter((o) => { return o.n; }).sort(byCount);
  }
  function mark(n, least) {                        // the size of a channel, or of an end of the bus
    return Math.max(least, frame().top * Math.sqrt(n / Math.max.apply(null, F.channels.map((c) => { return period ? Math.max(c.n[1], c.n[2]) : c.n[0]; }))));
  }
  // What stays put in every view: the heading, the size of each channel, and who else is on the bus.
  function standing() {
    nodeSvg.querySelectorAll(".asm-ch").forEach((el, i) => { el.setAttribute("r", mark(at(F.channels[i].n), narrow ? 3 : 4).toFixed(1)); });
    drawWriters();
  }
  function drawWriters() {
    const list = writers(), bus = frame().chans[0], x = bus.x - 92, most = scene.lines.max || Infinity;
    list.forEach((o) => { o.r = mark(o.n, 3); o.h = 2 * Math.max(10.5, o.r + 2); });
    $("also").innerHTML = "<li><b>Also on the bus</b></li>" + list.map((o) => { const d = (2 * o.r).toFixed(1); return '<li><i style="width:' + d + "px;height:" + d + 'px"></i>' + esc(o.label) + " " + fmt(o.n) + "</li>"; }).join("");
    if (!wide) return;
    let tall = sum(list.map((o) => { return o.h; })), y = Math.max(bus.y - 92, Math.min(bus.y + 104 - tall, bus.y - tall / 2));
    $("writers").innerHTML = text("asm-count", bus.x - 72, y - 7, "Also on the bus", ' text-anchor="end"') + list.map((o) => {
      const at = (y += o.h) - o.h / 2, wide = Math.min(8, Math.max(1, 8 * Math.pow(o.n / most, 0.6)));
      return '<path class="asm-wire" stroke-width="' + wide.toFixed(1) + '" d="M' + x + " " + at + "C" + (x + 46) + " " + at + " " + (bus.x - 50) + " " + bus.y + " " + bus.x + " " + bus.y + '"/><circle class="asm-writer" cx="' + x + '" cy="' + at + '" r="' + o.r.toFixed(1) + '"/>' +
        '<text class="asm-count" text-anchor="end" x="' + (x - 22) + '" y="' + (at + 4) + '"><tspan class="asm-strong">' + esc(o.label) + "</tspan> " + fmt(o.n) + "</text>";
    }).join("");
  }

  // Counts follow the focus: totals, or what the picked node sent and got there, in the channel's own words.
  function words(l, c) { return [[l.out, c.out_label], [l.in, c.in_label]].filter((r) => { return r[0]; }); }
  // One number for a group on a picked channel: both ways where they add up, else what ran.
  function single(l, c, bare) {
    const n = { agents: l.in || l.out, queue: l.in || l.out }[c.key] || l.n, word = { agents: l.in ? "run" : "started", queue: l.in ? "jobs run" : "jobs added", memory: "calls", ledger: "calls", mcp: "calls" }[c.key] || "messages";
    return !n ? "none" : bare ? fmt(n) : counted(n, word);
  }
  function noun(n, word) { return n === 1 ? word.replace(/s\b/, "") : word; }
  function counted(n, word) { return fmt(n) + " " + noun(n, word); }
  function runs(n) { return fmt(n) + (n === 1 ? " run or job" : " runs and jobs"); }
  function paint() {
    const s = scene, f = s.view ? focus : null, near = {}, g = f && s.groups.filter((x) => { return x.key === f; })[0], ch = f && f.slice(0, 3) === "ch:" ? channel(f.slice(3)) : null;
    const picks = f ? linesFrom(f) : s.main, pairs = g ? pairsOf(g) : [];
    wrap.classList.toggle("has-focus", !!f);
    if (f) picks.forEach((l) => { near[l.from] = near[l.to] = 1; });
    s.lines.forEach((l) => { l.on = picks.indexOf(l) >= 0; if (l.el) l.el.classList.toggle("is-on", l.on); });
    let start = performance.now(), more = false;
    for (let pi = 0; pi < picks.length; pi++) {
      if (!picks[pi].p && pi && performance.now() - start > 8) { more = true; break; }
      lay(picks[pi], picks);
    }
    if (more && !layRaf) layRaf = requestAnimationFrame(() => { layRaf = 0; paint(); });
    if (f) near[f] = 1;
    $("pair-lines").innerHTML = pairs.map((p) => {
      near[p.g.key] = 1;
      return '<path class="asm-pair" d="' + way({ x0: g.x, y0: g.y, x1: p.g.x, y1: p.g.y, w: 1.5, down: true }, [g, p.g], picks.filter((o) => { return o.p; }), false).d + '"/>';
    }).join("");
    s.groups.forEach((x) => { x.lit = !f || !!near[x.key]; });
    if (wide) $("writers").classList.toggle("is-off", !!f && f !== "ch:bus");
    nodeSvg.querySelectorAll(".asm-node").forEach((el) => {
      let key = el.dataset.key, out = el.querySelectorAll("[data-count]"), says;
      el.classList.toggle("is-dim", !!f && !near[key]);
      el.classList.toggle("is-focus", key === f);
      el.setAttribute("aria-pressed", String(key === picked));
      if (key === "you") {
        const from = g ? g.node : F.you, lost = at(from.unknown);
        says = [counted(at(from.you), "typed messages"), lost ? "+" + fmt(lost) + " sender unknown" : ""];
        if (narrow) {
          const x = Math.min(frame().you.x + frame().you.r + 10, W - textWidth(says[1], 12) - 4);
          [el.querySelector("[data-you]"), out[0], out[1]].forEach((t) => { t.setAttribute("x", x); });
        }
      } else if (key.slice(0, 3) === "ch:") {
        const c = channel(key.slice(3)), l = g && link(g.node, c.key), unit = c.key === "crss" ? "messages" : c.unit;
        says = !g ? [fmt(at(c.n)) + (narrow ? "" : " " + unit)] : frame().step < 130 || !l.n ? [single(l, c, narrow)] : words(l, c).map((r, i, all) => { return counted(r[0], r[1]) + (all[i + 1] ? "," : ""); });
        if (wide && frame().step < 112) says = says[0].split(/ (.*)/);
        if (!g) el.setAttribute("aria-label", c.label + ", " + fmt(at(c.n)) + " " + unit);
      } else {
        const o = s.groups.filter((x) => { return x.key === key; })[0], p = pairs.filter((x) => { return x.g === o; })[0];
        says = [o ? ch ? single(link(o.node, ch.key), ch, narrow) : f === "you" ? fmt(at(o.node.you)) + " typed" : p ? counted(p.n, "messages") : fmt(at(o.node.agents)) : ""];
        if (o && narrow) { const half = textWidth(says[0], 12) / 2 + 4; out[0].setAttribute("x", clamp(o.labelX, half, W - half)); }   // a count with its unit stays on the screen
      }
      out.forEach((t, i) => { t.textContent = says[i] || ""; });
    });
    $("ranks").querySelectorAll("[data-key]").forEach((el) => { el.setAttribute("aria-pressed", String(el.dataset.key === picked)); });
    if (legend && chanKey) chanKey.querySelectorAll(".asm-key-item").forEach((el) => {
      const key = el.dataset.key, c = channel(key.slice(3)), l = g && link(g.node, c.key), unit = c.key === "crss" ? "messages" : c.unit;
      const label = !g ? fmt(at(c.n)) : frame().step < 130 || !l.n ? single(l, c, narrow) : words(l, c).map((r) => { return counted(r[0], r[1]); }).join(", ");
      el.classList.toggle("is-dim", !!f && !near[key]);
      el.classList.toggle("is-focus", key === f);
      el.setAttribute("aria-pressed", String(key === picked));
      el.setAttribute("aria-label", c.label + ", " + fmt(at(c.n)) + " " + unit);
      el.querySelector("[data-count]").textContent = label;
    });
    if (still()) draw();
  }
  function pairsOf(g) {
    const out = [];
    scene.view.pairs.forEach((p) => {
      const a = scene.byKey[p.a], b = scene.byKey[p.b], o = a === g ? b : b === g ? a : null, n = at(p.n);
      if (!o || o === g || !n) return;
      const had = out.filter((x) => { return x.g === o; })[0];
      if (had) had.n += n; else out.push({ g: o, n: n });
    });
    return out.sort(byCount);
  }

  // ---- drawing: canvas ----
  let move = null, clock = 0, last = 0, raf = 0, timer = 0, seen = true, lastInput = performance.now();
  function still() { return (paused || !(scene && scene.view)) && !move; }   // the opening swarm waits, and leaves the time to the placing
  function place(d) {                              // where a dot of this scene is now; the clouds turn
    const p = d.spot, g = d.g, th = p.th + clock * g.spin;
    return [g.x + p.r * Math.cos(th), g.y + p.r * Math.sin(th)];
  }
  function aim(how) {                              // "cut": at once. "fly": to another view. "grow": another period, same places
    dots.forEach((d) => {
      d.fx = d.x; d.fy = d.y; d.fa = d.a; d.g = scene.home(d); d.spot = scene.spots.get(d) || null; d.ta = d.spot ? 1 : 0;
      if (how === "cut" || !d.fa) { const p = d.spot ? place(d) : [d.g.x, d.g.y]; d.fx = d.x = p[0]; d.fy = d.y = p[1]; }
      if (how === "cut") d.a = d.ta;
    });
    move = how === "cut" ? null : { from: performance.now(), ms: how !== "fly" ? 700 : last_scene.view ? 1200 : 900, fly: how === "fly", old: move && move.t < 0.4 ? move.old : last_scene, t: 0 };
    wake();
  }
  let last_scene = null;
  function stop() {
    if (timer) { clearTimeout(timer); timer = 0; }
    if (raf) { cancelAnimationFrame(raf); raf = 0; }
  }
  function wake() {
    if (!scene || !seen || document.hidden) { stop(); return; }
    if (timer) { clearTimeout(timer); timer = 0; }
    if (!raf) raf = requestAnimationFrame(tick);
  }
  function tick(now) {
    raf = 0;
    const base = W * H > 700000 ? 90 : 64;
    const pace = mapPace(move ? 0 : now - lastInput, base, seen && !document.hidden);
    if (!pace.every) return;
    if (now - last >= pace.every || move) {
      const dt = Math.min(pace.rate < 1 ? pace.every : 120, now - last) / 1000;
      if (!paused) clock += dt * pace.rate;
      last = now; draw(now, dt);
    }
    if (still()) return;
    const wait = pace.rate < 1 ? Math.max(16, pace.every - (performance.now() - last)) : 0;
    if (wait) timer = setTimeout(() => { timer = 0; wake(); }, wait);
    else wake();
  }
  // The cloud's own colours, blurred: only the shadow of a drawing made off the canvas lands on it.
  function glow(g) {
    if (g.glow) return g.glow;
    const R = Math.ceil(g.r * Lay.ROUND + 46), c = document.createElement("canvas"), x = c.getContext("2d"), off = 4 * R;
    c.width = c.height = R;                        // drawn at half size
    TONES.forEach((t, tone) => {
      const list = g.dots.filter((d) => { return d.tone === tone; });
      if (!list.length) return;
      x.shadowBlur = 17; x.shadowOffsetX = off; x.shadowColor = x.fillStyle = color[t]; x.beginPath();
      list.forEach((d) => { const p = scene.spots.get(d), px = (R + p.r * Math.cos(p.th)) / 2 - off, py = (R + p.r * Math.sin(p.th)) / 2; x.moveTo(px + 6, py); x.arc(px, py, 6, 0, TAU); });
      x.fill();
    });
    return (g.glow = { c: c, R: R });
  }
  function haloes(s, share) {
    if (share > 0 && haze) s.groups.forEach((g) => {
      if (!g.dots.length || !(g.glow || s === scene)) return;
      const h = glow(g);
      ctx.save(); ctx.globalAlpha = haze * share * (0.12 + 0.88 * g.k) ; ctx.translate(g.x, g.y); ctx.rotate(clock * g.spin); ctx.drawImage(h.c, -h.R, -h.R, 2 * h.R, 2 * h.R); ctx.restore();
    });
  }
  function draw(now, dt) {
    if (!scene) return;
    let s = scene, t = 1, dpr = canvas.width / W, batch = {}, drift = narrow ? 0.8 : 1.5;
    let size = clamp(s.step * 0.215, narrow ? 1.4 : 2, narrow ? 2.4 : 3.8), i, d;
    if (move) { t = move.t = clamp(((now || performance.now()) - move.from) / move.ms, 0, 1); if (t === 1) move = null; }
    s.groups.forEach((g) => { const to = g.lit ? 1 : 0; g.k = still() || !dt ? to : g.k + (to - g.k) * Math.min(1, dt * 11); });
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    if (move && move.old && move.old !== s) haloes(move.old, 1 - t / 0.35);
    haloes(s, move ? clamp((t - 0.55) / 0.45, 0, 1) : 1);
    for (i = 0; i < dots.length; i++) {
      d = dots[i];
      if (move) {                                  // each leaves a little later than the last, on its own slight curve
        const u = move.fly ? clamp((t * 1.3 - d.late), 0, 1) : t, e = u < 0.5 ? 4 * u * u * u : 1 - Math.pow(2 - 2 * u, 3) / 2;
        const to = d.spot ? place(d) : [d.fx, d.fy], dx = to[0] - d.fx, dy = to[1] - d.fy, bow = move.fly ? d.bow * Math.sin(Math.PI * e) : 0;
        d.x = d.fx + dx * e - dy * bow; d.y = d.fy + dy * e + dx * bow; d.a = d.fa + (d.ta - d.fa) * e;
      } else { if (d.spot) { const p = place(d); d.x = p[0]; d.y = p[1]; } d.a = d.ta; }
      if (d.a < 0.02 || (filter && shownKeys.includes(d[viewKey]) && category(filter.field, d[filter.field]) !== filter.value)) continue;
      d.px = d.x + drift * Math.sin(clock * d.pace + d.phase); d.py = d.y + drift * Math.cos(clock * d.pace * 0.8 + d.phase * 2);
      const key = d.g.i * 100 + d.tone * 10 + Math.round(d.a * 9);
      (batch[key] || (batch[key] = [])).push(d);
    }
    const spokes = move && move.fly ? clamp((t - 0.7) / 0.3, 0, 1) : 1;
    Object.keys(batch).forEach((key) => {
      const list = batch[key], g = s.groups[Math.floor(key / 100)], tone = Math.floor(key % 100 / 10), a = key % 10 / 9;
      ctx.strokeStyle = ctx.fillStyle = color[TONES[tone]];
      if (spokes) {
        ctx.globalAlpha = (0.03 + 0.12 * g.k) * a * spokes; ctx.lineWidth = 0.7; ctx.beginPath();
        list.forEach((d) => { ctx.moveTo(g.x, g.y); ctx.lineTo(d.px, d.py); });
        ctx.stroke();
      }
      ctx.globalAlpha = (0.14 + 0.82 * g.k) * a; ctx.beginPath();
      list.forEach((d) => { const r = size * d.big * (tone ? 1 : 1.45); ctx.moveTo(d.px + r, d.py); ctx.arc(d.px, d.py, r, 0, TAU); });
      ctx.fill();
    });
    if (move || paused) return;
    // pulses: more on busier lines, going down for what is sent and up for what is read
    s.lines.forEach((l, k) => {
      if (!l.on || !l.p || (l.quiet && !focus)) return;
      const many = Math.max(1, Math.round(l.w / 2)), r = Math.min(2.4, 1.1 + l.w * 0.2);
      ctx.fillStyle = l.ch ? color.pulse : color.you;
      for (let j = 0; j < many; j++) {
        let u = (clock * 0.09 + j / many + k * 0.137) % 1;
        if (l.up && (j + 0.5) / many < l.up) u = 1 - u;
        const v = u * (l.p.length - 1), q = Math.min(l.p.length - 2, Math.floor(v)), a = l.p[q], b = l.p[q + 1];
        const x = a[0] + (b[0] - a[0]) * (v - q), y = a[1] + (b[1] - a[1]) * (v - q);
        ctx.globalAlpha = (focus ? 0.9 : 0.6) * (l.ch ? clamp((Math.hypot(x - l.g.x, y - l.g.y) / l.g.r - 0.8) / 0.9, 0, 1) : 1) * Math.min(1, (1 - u) * 20);
        ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fill();
      }
    });
  }

  // ---- detail panel ----
  const byCount = function (a, b) { return b.n - a.n; }, COLUMN = { team: 0, kind: 1, job: 2, repo: 4 }, ways = {};
  (F.surfaces || []).forEach((w) => { ways[w.key] = w; });
  function amount(n, word) { return fmt(n) + (word ? " <small>" + esc(noun(n, word)) + "</small>" : ""); }
  // list: {label, cells: [html], tone}. o: {cls, heads: a word for each column, most: rows before "n more"}
  function table(title, list, o) {
    if (!list.length) return "";
    o = o || {};
    const cut = o.most && list.length > o.most + 1 ? o.most : list.length;
    const rows = list.map((r) => {
      return '<tr><th scope="row">' + (r.tone ? '<i class="asm-c-' + r.tone + '"></i>' : "") + esc(r.label) + (r.note ? "<br><small>" + esc(r.note) + "</small>" : "") + "</th>" + r.cells.map((c) => { return "<td>" + c + "</td>"; }).join("") + "</tr>";
    });
    const head = o.heads ? "<thead><tr>" + [title].concat(o.heads).map((h) => { return '<th scope="col">' + esc(h) + "</th>"; }).join("") + "</tr></thead>" : "";
    function grid(head, rows) { return "<table" + (o.heads ? ' class="is-split"' : "") + ">" + head + "<tbody>" + rows.join("") + "</tbody></table>"; }
    return (title && !head ? "<h3" + (o.cls ? ' class="' + o.cls + '"' : "") + ">" + esc(title) + "</h3>" : "") + grid(head, rows.slice(0, cut)) +
      (cut < rows.length ? "<details><summary>" + (rows.length - cut) + " more</summary>" + grid("", rows.slice(cut)) + "</details>" : "");
  }
  function columns(c) { return [c.out_label, c.in_label].filter(Boolean); }
  function split(l, c) { return [l.out, l.in].slice(0, columns(c).length).map((n) => { return n ? fmt(n) : ""; }); }
  let shownKeys = [];                              // the groups the panel speaks of
  function detail() {
    if (!picked) return;
    const g = scene.groups.filter((x) => { return x.key === picked; })[0] || wholeGroup(picked);
    shownKeys = g ? g.keys : [];
    const when = period ? ", " + F.periods[period].label : "", show = g ? ofGroup(g) : picked === "you" ? ofYou() : ofChannel(channel(picked.slice(3)));
    $("panel-head").innerHTML = "<h2>" + esc(show.title) + "</h2><p>" + esc(show.says + when) + "</p>";
    $("panel-body").innerHTML = show.html;
    $("panel-body").scrollTop = panel.scrollTop = 0;
  }
  const jobs = { chat: "chat & leads", build: "builds", review: "reviews", scan: "scans", plan: "planning", land: "landing", unknown: "not recorded" };
  function category(field, key) { return field === "job" && !jobs[key] ? "unknown" : key; }
  function ranked(counts) {
    return Object.entries(counts).map(([k, n]) => ({ k, n })).sort((a, b) => {
      return remainder(a.k) - remainder(b.k) || byCount(a, b);
    });
  }
  function tally(g, field) {
    const counts = Object.create(null);
    F.cells.forEach((c) => {
      if (!g.keys.includes(c[COLUMN[viewKey]]) || !at(c[3])) return;
      const key = category(field, c[COLUMN[field]]);
      counts[key] = (counts[key] || 0) + at(c[3]);
    });
    return ranked(counts);
  }
  function summary(g, width) {
    const parts = g.jobs.slice(0, 2).map(({ k, n }) => {
      const pct = Math.round(100 * n / at(g.node.agents));
      return (pct || "<1") + "% " + jobs[k];
    });
    const both = parts.join(", ");
    return width && textWidth(both, 12) > width ? parts[0] : both;
  }
  function filters(g, field, title, rows) {
    if (!rows.length) return "";
    const names = new Map(viewOf(field).nodes.map((n) => [n.key, n.label]));
    return "<h3>" + title + "</h3>" + rows.map(({ k, n }) => {
      const label = field === "job" ? jobs[k] : names.get(k);
      const bar = field === "job" ? '<i style="width:' + 100 * n / at(g.node.agents) + '%"></i>' : "";
      return '<button class="asm-filter" data-field="' + field + '" data-value="' + esc(k) + '" aria-pressed="false">' +
        '<span>' + esc(label) + "</span><b>" + fmt(n) + "</b>" + bar + "</button>";
    }).join("");
  }
  let filter = null;
  panel.addEventListener("click", (e) => {
    const row = e.target.closest(".asm-filter");
    if (!row) return;
    filter = row.getAttribute("aria-pressed") === "true" ? null : row.dataset;
    panel.querySelectorAll(".asm-filter").forEach((b) => b.setAttribute("aria-pressed", String(!!filter && row === b)));
    draw();
  });
  function swarmRow([label, n, counts, first, last]) {
    if (!counts) return { label, cells: [fmt(n)] };
    const mix = {};
    Object.entries(counts).forEach(([key, count]) => {
      const k = category("job", key);
      mix[k] = (mix[k] || 0) + count;
    });
    const work = ranked(mix).map(({ k, n }) => jobs[k] + " " + fmt(n)).join(", ");
    return { label, note: work + " · " + first + (first === last ? "" : " – " + last), cells: [fmt(n)] };
  }
  function ofGroup(g) {
    const total = at(g.node.agents), mix = TONES.map(() => { return 0; });
    function top(key, title, most) {
      if (key === scene.view.key) return "";
      const list = tally(g, key), rest = sum(list.slice(most).map((r) => { return r.n; })), names = viewOf(key).nodes;
      return table(title, list.slice(0, most).map((r) => {
        return { label: names.filter((n) => { return n.key === r.k; })[0].label, cells: [fmt(r.n)], tone: key === "kind" ? TONES[toneOf(r.k)] : "" };
      }).concat(rest ? [{ label: "All others", cells: [fmt(rest)] }] : []));
    }
    tally(g, "kind").forEach((k) => { mix[toneOf(k.k)] += k.n; });
    const members = scene.view.nodes.filter((node) => g.keys.includes(node.key));
    const biggest = members.flatMap((node) => node.swarms[period]).sort((a, b) => b[1] - a[1]).slice(0, 5);
    const more = top("team", "Teams", 5) + servers([g]);
    const worked = (g.node.work || []).filter((r) => { return at(r.n); }).map((r) => { return { label: r.label, cells: [fmt(at(r.n))] }; });
    return { title: g.label, says: runs(total) + (total ? " · " + summary(g) : ""),
      html: (g.node.about ? '<p class="asm-about">' + esc(g.node.about) + "</p>" : "") + filters(g, "job", "Job types", g.jobs) + filters(g, "repo", "Repositories", tally(g, "repo").slice(0, 5)) +
        table(g.many ? "Biggest swarms by group" : "Biggest swarms", biggest.map(swarmRow)) +
        '<div class="asm-mix">' + mix.map((n, i) => { return n ? '<i class="asm-c-' + TONES[i] + '" style="flex-grow:' + n + '"></i>' : ""; }).join("") + "</div>" + top("kind", "", 5) + (g.many ? table("Made of", g.node.swarms[period].filter((r) => r[1]).map(swarmRow)) : "") +
        table("Typed messages", [["From the operator", g.node.you], ["Clicked replies", g.node.clicked], ["Sender unknown", g.node.unknown]].filter((r) => { return at(r[1]); }).map((r) => { return { label: r[0], cells: [fmt(at(r[1]))] }; })) +
        table("Teams that did the work", worked) +
        '<h3>Channels</h3><ul class="asm-rows">' + F.channels.map((c) => {
          const parts = words(link(g.node, c.key), c).map((r) => { return amount(r[0], r[1]); });
          return parts.length ? "<li>" + esc(c.label) + "<span>" + parts.join(", ") + "</span></li>" : "";
        }).join("") + "</ul>" +
        table("Messages with", pairsOf(g).map((p) => { return { label: p.g.label, cells: [fmt(p.n)] }; }), { cls: "asm-dotted", most: 5 }) +
        (more ? "<details><summary>Teams and servers</summary>" + more + "</details>" : "") };
  }
  function ofYou() {
    function leadTable(title, kind) {
      if (!F.you.leads) return "";
      const rows = (F.you.leads[kind] || []).map((r) => {
        const n = at(r.n);
        return { label: r.label, n: n, cells: [fmt(n)] };
      }).filter((r) => r.n).sort(byCount);
      return table(title, rows, { most: 8 });
    }
    const typed = scene.groups.map((g) => { return { label: g.label, n: at(g.node.you) }; }).filter((r) => { return r.n; }).sort(byCount);
    const gone = at(F.you.you) - sum(typed.map((r) => { return r.n; }));
    if (gone > 0) typed.push({ label: "Sessions that never answered", n: gone });
    return { title: "The operator", says: fmt(at(F.you.you)) + " typed messages",
      html: table("Not in that number", [["Clicked replies", F.you.clicked], ["Terminal messages, sender unknown", F.you.unknown]].map((r) => { return { label: r[0], cells: [fmt(at(r[1]))] }; })) +
        table("Typed to", typed.map((r) => { return { label: r.label, cells: [fmt(r.n)] }; }), { most: 8 }) +
        leadTable("Of these, to sessions that passed work on", "typed") +
        leadTable("Passed on to", "sent") };
  }
  function ofChannel(c) {
    const way = ways[c.key] || { label: c.label, what: "" }, beside = c.outside.map((o) => { return { label: o.label, cells: split({ out: at(o.out), in: at(o.in) }, c), n: at(o.out) + at(o.in) }; });
    const lost = scene.view.unplaced[c.key];
    if (lost) beside.push({ label: "Mailboxes shared across groups", cells: split({ out: at(lost.out), in: at(lost.in) }, c), n: at(lost.out) + at(lost.in) });
    return { title: way.label, says: fmt(at(c.n)) + " " + c.unit,
      html: "<p>" + esc(way.what) + "</p>" + table(c.key === "mcp" ? "Not counted: calls to our own server" : "Also using it", beside.filter((r) => { return r.n; }), { heads: columns(c) }) +
        table("By " + scene.view.label.toLowerCase(), scene.groups.map((g) => { const l = link(g.node, c.key); return { label: g.label, cells: split(l, c), n: l.n }; }).filter((r) => { return r.n; }).sort(byCount), { heads: columns(c), most: 6 }) +
        (c.key === "mcp" ? servers(scene.groups) : "") };
  }
  function servers(groups) {
    const n = {};
    groups.forEach((g) => { const p = (g.node.channels.mcp || {}).parts || {}; Object.keys(p).forEach((k) => { n[k] = (n[k] || 0) + at(p[k]); }); });
    return table("MCP calls by server", Object.keys(n).filter((k) => { return n[k]; }).map((k) => { return { label: k, cells: [fmt(n[k])], n: n[k] }; }).sort(byCount));
  }
  // ---- interaction ----
  // A team the map folded away on this screen lights the cloud that holds it.
  function drawn(key) {
    const own = key && scene && scene.groups.filter((g) => { return g.keys.includes(key); })[0];
    return own ? own.key : key;
  }
  function wholeGroup(key) { return groupsOf(scene.view, true).filter((g) => { return g.key === key; })[0]; }
  function setFocus(key) { key = drawn(key); if (key !== focus) { focus = key; paint(); } }
  function sheet(tall) { panel.classList.toggle("is-tall", tall); $("grow").textContent = tall ? "Less" : "More"; $("grow").setAttribute("aria-expanded", String(tall)); }
  function pick(key) {
    filter = null;
    if (!scene || !scene.view) { picked = focus = key; return; }   // shown once the groups are
    if (!key && panel.contains(document.activeElement)) { putBack = true; const el = nodeSvg.querySelector('[data-key="' + picked + '"]') || (chanKey && chanKey.querySelector('[data-key="' + picked + '"]')); if (el) el.focus({ preventScroll: true }); putBack = false; }
    picked = key; focus = drawn(key);
    if (!key) sheet(false);
    panel.hidden = !key;
    detail(); paint(); reveal(); remember();
    if (key) headIn();
  }
  function headIn() {
    // on a wide window the panel stands under the map: bring its head into view, but never push the picked team under the header
    if (getComputedStyle(panel).position === "static") {
      const el = nodeSvg.querySelector('[data-key="' + focus + '"]'), header = document.querySelector(".site-header");
      let below = panel.getBoundingClientRect().top - (window.innerHeight - 260);
      if (el) below = Math.min(below, el.getBoundingClientRect().top - (header ? header.getBoundingClientRect().bottom : 0) - 8);
      const above = panel.getBoundingClientRect().top - (header ? header.getBoundingClientRect().bottom : 0) - 8;
      if (above < 0) below = above;                // picked from the Legend, further down: back up to the panel; else never up
      if (below > 0 || above < 0) window.scrollBy({ top: below, behavior: calm.matches ? "auto" : "smooth" });
    }
  }
  function reveal() {                              // on small screens, keep the channel row above the sheet
    if (getComputedStyle(panel).position === "static") return;
    let box = wrap.getBoundingClientRect(), bottom = box.bottom, under = picked && panel.offsetWidth > window.innerWidth * 0.8 ? bottom - (window.innerHeight - panel.offsetHeight) : 0;
    if (picked === "you") under = Math.min(under, box.top);   // You stays on screen
    // picked from the Legend, with the map gone up: back to it, the picked name on screen and the map's foot over the sheet
    const key = '[data-key="' + focus + '"]', el = picked && (scene.labels.querySelector(key) || nodeSvg.querySelector(key)), header = document.querySelector(".site-header");
    const head = header ? header.getBoundingClientRect().bottom : 0, up = !!el && el.getBoundingClientRect().bottom < head;
    if (up) under = Math.min(under || bottom - window.innerHeight, el.getBoundingClientRect().top - head - 8);
    if (under > 0 || up) window.scrollBy({ top: under, behavior: calm.matches ? "auto" : "smooth" });
  }
  function keyOf(e) { const n = e.target.closest && e.target.closest(".asm-node"); return n ? n.dataset.key : null; }
  // pointermove, not pointerover: a page that scrolls under a still mouse must not change the team in focus
  nodeSvg.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") setFocus(keyOf(e) || picked); });
  nodeSvg.addEventListener("pointerleave", () => { setFocus(picked); });
  nodeSvg.addEventListener("click", (e) => { const k = keyOf(e); pick(k === picked ? null : k); });
  // on the wrapper: a focus listener on an SVG makes the SVG itself a tab stop
  wrap.addEventListener("focusin", (e) => { if (!putBack && e.target.matches(".asm-node:focus-visible")) setFocus(keyOf(e)); });
  wrap.addEventListener("focusout", () => { if (!putBack) setFocus(picked); });
  nodeSvg.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); const k = keyOf(e); pick(k === picked ? null : k); } });
  if (chanKey) {
    chanKey.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") setFocus(keyOf(e) || picked); });
    chanKey.addEventListener("pointerleave", () => { setFocus(picked); });
    chanKey.addEventListener("click", (e) => { const k = keyOf(e); pick(k === picked ? null : k); });
    chanKey.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); const k = keyOf(e); pick(k === picked ? null : k); } });
    chanKey.addEventListener("focusin", (e) => { if (!putBack && e.target.matches(".asm-node:focus-visible")) setFocus(keyOf(e)); });
    chanKey.addEventListener("focusout", () => { if (!putBack) setFocus(picked); });
  }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && (picked || focus)) pick(null); });
  $("clear").addEventListener("click", () => { pick(null); });
  $("grow").addEventListener("click", () => { sheet(!panel.classList.contains("is-tall")); });
  $("pause").addEventListener("click", () => { paused = !paused; label(); wake(); });
  function label() { $("pause").textContent = paused ? "Play" : "Pause"; $("pause").setAttribute("aria-label", paused ? "Play motion" : "Pause motion"); }

  // To the view and period now set, as soon as that view's groups have their places.
  let due = null, fromRanks = false;               // a team picked from the Legend in another view: its panel is brought in too
  function show(how) { const waiting = due; due = how; if (!waiting) step(); }
  function step() {
    const first = !scene.view;
    if (!placed(viewOf(viewKey), first ? 30 : 12)) { (first ? setTimeout : requestAnimationFrame)(step); return; }
    const how = due; due = null; change(how); ahead();
  }
  let later = window.requestIdleCallback || function (f) { setTimeout(f, 30); }, early = false;
  function ahead() {                               // the other views, in idle time, so a switch is quick
    if (early) return;
    const next = F.views.filter((v) => { return !placed(v, 0); })[0];
    if (next) { early = true; later(() => { early = false; placed(next, 6); ahead(); }); }
  }
  function change(how) {
    filter = null;
    let active = document.activeElement, key = active && active.closest && active.closest(".asm-node") && active.dataset.key, old = scene;
    if (paused) how = "cut";
    last_scene = old; scene = build();
    const whole = picked && wholeGroup(picked);
    if (!whole && drawn(picked) !== picked) picked = drawn(picked);   // a link to a team inside a shared cluster opens that cluster
    if (picked && picked !== "you" && !whole && !scene.groups.some((g) => { return g.key === picked && !g.gone; }) && !(picked.slice(0, 3) === "ch:" && channel(picked.slice(3)))) picked = null;   // not in this view
    focus = drawn(picked); panel.hidden = !picked;
    if (!picked) sheet(false);
    swap(old, how); standing(); drawRanks(); aim(how);
    detail(); paint();
    if (fromRanks && picked) headIn();
    fromRanks = false;
    if (old && old.view) reveal();   // a page opening from an address is placed by the article, not scrolled again here
    if (key) { active = nodeSvg.querySelector('[data-key="' + key + '"]') || (chanKey && chanKey.querySelector('[data-key="' + key + '"]')); if (active) { putBack = true; active.focus({ preventScroll: true }); putBack = false; } }
  }
  // Labels and lines of the old view fade out while its dots leave; the new ones fade in as they land.
  // When the page opens they come first, and the swarm flies out to them.
  function swap(old, how) {
    [["strokes", $("strokes")], ["labels", $("groups")]].forEach((p) => {
      const now = scene[p[0]], was = old && old !== scene && old[p[0]];
      now.getAnimations().forEach((a) => { a.cancel(); });
      if (how === "cut" || (how === "grow" && p[0] === "labels")) p[1].replaceChildren(now);
      else {
        p[1].appendChild(now);
        if (was) fadeOut(was, () => { return scene !== old; });
        now.animate([{ opacity: 0 }, { opacity: 0, offset: old.view ? 0.62 : 0 }, { opacity: 1 }], { duration: !old.view ? 600 : how === "fly" ? 1450 : 800 });
      }
    });
    if (how === "grow" && old) old.groups.forEach((a) => {   // a label keeps standing on its cloud
      const b = scene.groups.filter((g) => { return g.key === a.key; })[0], el = b && scene.labels.querySelector('[data-key="' + b.key + '"]');
      if (el) el.querySelectorAll("text, .asm-label").forEach((t) => { t.animate([{ transform: "translate(" + (a.x0 - b.x0) + "px," + (a.y0 - b.y0) + "px)" }, { transform: "none" }], { duration: 700, easing: "cubic-bezier(.65,0,.35,1)" }); });
    });
  }

  // The scene is kept for a return to its view, so the fade is taken off it once it has gone.
  function fadeOut(el, gone) {
    const fade = el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, fill: "forwards" });
    fade.onfinish = function () { if (gone()) el.remove(); fade.cancel(); };
  }

  function press() {
    document.querySelectorAll("[data-view]").forEach((b) => { b.setAttribute("aria-pressed", String(b.dataset.view === viewKey)); });
    document.querySelectorAll("[data-period]").forEach((b) => { b.setAttribute("aria-pressed", String(b.dataset.period === F.periods[period].key)); });
  }
  document.querySelectorAll("[data-view]").forEach((b) => { b.addEventListener("click", () => { if (viewKey !== b.dataset.view) { viewKey = b.dataset.view; press(); show("fly"); remember(); } }); });
  document.querySelectorAll("[data-period]").forEach((b) => {
    b.addEventListener("click", () => { const p = F.periods.map((x) => { return x.key; }).indexOf(b.dataset.period); if (p !== period) { period = p; press(); show("grow"); remember(); } });
  });
  // The address names what is shown, so a link opens it: #repo, #team.after, #team.all.research
  function remember() {
    const to = [viewKey, F.periods[period].key].concat(picked || []).join(".");
    try { history.replaceState(null, "", to === "team.all" ? location.pathname + location.search : "#" + to); } catch (e) { /* the map works without it */ }
  }
  function recall() {
    let hash = location.hash.slice(1), p;
    try { p = decodeURIComponent(hash).split("."); } catch (e) { p = []; }
    const k = F.periods.map((x) => { return x.key; }).indexOf(p[1]);
    if (viewOf(p[0])) { viewKey = p[0]; period = Math.max(0, k); picked = p.slice(2).join(".") || null; }
    press();
  }
  recall();
  window.addEventListener("hashchange", () => { recall(); show("fly"); });

  function readColors() {
    const probe = document.createElement("i"), css = getComputedStyle(wrap);
    wrap.appendChild(probe);
    TONES.concat("you", "pulse").forEach((t) => { probe.className = "asm-c-" + t; color[t] = getComputedStyle(probe).backgroundColor; });
    probe.remove(); haze = parseFloat(css.getPropertyValue("--asm-haze")) || 0;    Object.keys(scenes).forEach((id) => { scenes[id].groups.forEach((g) => { g.glow = null; }); });
  }
  function resize() {
    const r = wrap.getBoundingClientRect();
    if (!r.width || (Math.round(r.width) === W && Math.round(r.height) === H)) return;
    W = Math.round(r.width); H = Math.round(r.height); frames = null; scenes = {};
    narrow = W < 720; stacked = W < 1000; wide = !stacked; stagger = !wide && W / F.channels.length < 112; legend = W < 600;
    mode = narrow ? "phone" : stagger ? "tablet" : wide ? "wide" : "middle";
    document.body.classList.toggle("asm-has-writers", wide);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = W * dpr; canvas.height = H * dpr;
    drawFrame();
    ["strokes", "groups", "pair-lines"].forEach((id) => { $(id).replaceChildren(); });
    scene = swarm(); standing(); aim("cut"); paint();
    show("fly");
  }

  // ---- the teams ranked, the same list at every width, whatever the map had to fold to fit ----
  let allRanks = false;
  function drawRanks() {
    const box = $("ranks"), all = groupsOf(viewOf("team"), true), n = function (g) { return at(g.node.agents); };
    // buckets of many projects, and work with no team, are not one team: they stay in the summed row
    const ranked = all.filter((g) => { return n(g) && ["tail", "general", "queue", "oneshot"].indexOf(g.key) < 0; }).sort((a, b) => { return n(b) - n(a); });
    const shown = allRanks ? ranked : ranked.slice(0, 5), most = shown.length ? n(shown[0]) : 1, rest = sum(all.map(n)) - sum(shown.map(n));
    const when = period ? ", " + document.querySelector('[data-period="' + F.periods[period].key + '"]').textContent : "";
    box.innerHTML = "<h4>Biggest teams by runs and jobs" + esc(when) + "</h4><ol>" + shown.map((g) => {
      return '<li><button class="asm-filter" type="button" data-key="' + g.key + '" aria-pressed="' + (g.key === picked) + '"><span>' + esc(g.label) + "</span><b>" + fmt(n(g)) + '</b><i style="width:' + (100 * n(g) / most).toFixed(1) + '%"></i></button></li>';
    }).join("") + (rest ? '<li class="asm-rest"><span>All other teams and unsorted work</span><b>' + fmt(rest) + "</b></li>" : "") + "</ol>" +
      (ranked.length > 5 ? '<button class="fl-btn asm-more" type="button" aria-expanded="' + allRanks + '">' + (allRanks ? "Show 5 rows" : "Show all " + ranked.length + " teams") + "</button>" : "");
  }
  $("ranks").addEventListener("click", (e) => {
    if (e.target.closest(".asm-more")) { allRanks = !allRanks; drawRanks(); $("ranks").querySelector(".asm-more").focus({ preventScroll: true }); return; }
    const row = e.target.closest("[data-key]"), k = row && row.dataset.key;
    if (!k || !scene || !scene.view) return;
    if (viewKey === "team") pick(k === picked ? null : k);
    else { viewKey = "team"; picked = k; fromRanks = true; press(); show("fly"); remember(); }
  });

  // ---- legend ----
  function renderLegend() {
    const others = F.kinds.filter((k) => { return toneOf(k.key) === 5 && k.models.length; }).map((k) => { return k.label.replace(" queue jobs", ""); });
    const models = F.kinds.filter((k) => { return k.key === "q-deepseek"; })[0].models.join(", ");
    $("legend").innerHTML = [["lead", "Claude lead sessions"], ["sub", "Claude subagents"], ["script", "Claude script calls"], ["codex", "Codex"], ["deepseek", "DeepSeek queue jobs", models], ["queue", "Other queue jobs", others.join(", ")]].map((r) => {
      return '<li><i class="asm-c-' + r[0] + '"></i><b>' + esc(r[1]) + "</b>" + (r[2] ? "<small>" + esc(r[2]) + "</small>" : "") + "</li>";
    }).join("");
    $("keys").innerHTML = '<li><i class="asm-c-pulse"></i>1 dot = ' + DOT + ' runs or jobs, coloured by kind of agent</li><li><i class="asm-stroke asm-stroke--you"></i>the operator’s typed messages</li><li><i class="asm-stroke"></i>messages, calls and jobs, wider is more</li><li class="asm-hint">Only the main lines. Pick a name for more.</li>';
  }
  renderLegend();

  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { readColors(); draw(); });
  calm.addEventListener("change", () => { paused = calm.matches; label(); wake(); });
  document.addEventListener("visibilitychange", wake);
  if (window.IntersectionObserver) new IntersectionObserver((e) => { seen = e[e.length - 1].isIntersecting; if (seen && !still()) wake(); else if (!seen) stop(); }).observe(wrap);
  // A panel that floats over the page goes once the reader leaves the map and its Legend; one that stands under it stays.
  let overMap = false;
  if (window.IntersectionObserver) new IntersectionObserver((e) => {
    const now = e[e.length - 1].isIntersecting;
    if (overMap && !now && picked && getComputedStyle(panel).position === "fixed") pick(null);
    overMap = now;
  }, { rootMargin: "-35% 0px -35% 0px" }).observe(wrap.closest(".asm-viz"));
  function touchInput() { lastInput = performance.now(); wake(); }
  ["pointermove", "pointerdown", "keydown", "touchstart", "wheel", "scroll"].forEach((n) => { window.addEventListener(n, touchInput, { passive: true }); });
  family = getComputedStyle(document.body).fontFamily; readColors(); label();
  Promise.resolve(document.fonts && Promise.all(["400", "700"].map((w) => { return document.fonts.load(w + " 13px " + family); }))).catch(() => {}).then(() => {
    let wait = 0;
    resize(); new ResizeObserver(() => { clearTimeout(wait); wait = setTimeout(resize, 120); }).observe(wrap);
  });
}
if (typeof document !== "undefined") initMap();
