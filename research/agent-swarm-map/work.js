// Fills work.html, or, given a box, the named parts of it inside the article; their counting rules go to rulesBox.
function mountWork(box, parts, rulesBox) {
  "use strict";
  const W = window.WORK, words = window.DAY.text;
  const main = box || document.getElementById("sections"), rules = box ? rulesBox : document.getElementById("rules");
  const toc = box ? null : document.getElementById("toc");
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = words(text);
    return n;
  }
  function makeTable(cols, rows) {
    const wrap = el("div", "scroll");
    const t = el("table", "wk-table asm-stack");
    // a column of names after the first reads from the left, next to the name before it
    const word = cols.map((_c, i) => { return i > 0 && rows.length > 0 && rows.every((r) => { return !/^[-\d]/.test(String(r[i])); }); });
    const head = t.createTHead().insertRow();
    cols.forEach((c, i) => {
      const th = el("th", word[i] ? "wk-word" : "", c);
      th.scope = "col";
      head.appendChild(th);
    });
    const body = t.createTBody();
    rows.forEach((r) => {
      const tr = body.insertRow();
      r.forEach((c, i) => {
        const cell = el(i === 0 ? "th" : "td", word[i] ? "wk-word" : "", words(c).replace("(so far)", "(so\u00a0far)"));
        cell.dataset.label = words(cols[i]);
        if (i === 0) cell.scope = "row";
        tr.appendChild(cell);
      });
    });
    wrap.appendChild(t);
    return wrap;
  }
  // Bars true to value: two for a before and after (the last row, a count, goes to the key), else one.
  function barList(rows, sides, most) {
    const list = el("ul", "bars");
    rows.forEach((r) => {
      const li = el("li"), runs = el("span", "runs");
      li.appendChild(el("span", "", r[0]));
      sides.forEach((cls, i) => {
        const run = el("span", "run " + cls), track = el("span", "track"), bar = el("i");
        bar.style.width = (100 * parseFloat(r[i + 1]) / most).toFixed(3) + "%";
        track.appendChild(bar);
        run.appendChild(track);
        run.appendChild(el("b", "", r[i + 1]));
        runs.appendChild(run);
      });
      li.appendChild(runs);
      list.appendChild(li);
    });
    return list;
  }
  function makeBars(t) {
    const box = el("div", "wk-bars"), keys = el("ul", "chart-legend"), sides = ["is-line", "is-ink"];
    const shares = t.rows.slice(0, -1), total = t.rows[t.rows.length - 1];
    sides.forEach((cls, i) => {
      const li = keys.appendChild(el("li"));
      li.appendChild(el("i", "k-" + cls.slice(3)));
      li.appendChild(document.createTextNode(words(t.cols[i + 1]) + ": " + total[i + 1] + " lines"));
    });
    box.appendChild(keys);
    box.appendChild(barList(shares, sides, Math.max.apply(null, shares.map((r) => { return Math.max(parseFloat(r[1]), parseFloat(r[2])); }))));
    return box;
  }
  function makeChart(t) {
    const box = el("div", "wk-bars");
    box.appendChild(barList(t.rows, ["is-ink"], Math.max.apply(null, t.rows.map((r) => { return parseFloat(r[1]); }))));
    return box;
  }
  // Rows the public copy could only number say nothing on their own: two or more are added up as "Others".
  const NUMBERED = /^(Session|Provider|Model|research-)\s?-?\d+$/, COUNT = /^\d[\d,]*$/;
  function pool(rows) {
    const anon = rows.filter((r) => { return r.some((c) => { return NUMBERED.test(c); }); });
    const names = anon.length ? anon[0].findIndex((c) => { return COUNT.test(c) || /%$/.test(c); }) : 0;
    const summed = anon.length > 1 && names > 0 && anon.every((r) => { return r.slice(names).every((c) => { return COUNT.test(c); }); });
    if (!summed) return rows.map((r) => { return r.map((c) => { return String(c).replace(/^Provider (\d+)$/, (_m, k) => { return "Unnamed provider " + k; }); }); });
    const others = anon[0].map((_c, i) => {
      if (i < names) return i ? "" : anon.length + " others";
      return anon.reduce((s, r) => { return s + Number(String(r[i]).replace(/,/g, "")); }, 0).toLocaleString("en-US");
    });
    return rows.filter((r) => { return anon.indexOf(r) < 0; }).concat([others]);
  }
  // A folded table stands with the counting rules only. Every row is shown.
  function addTables(into, s, folded, level) {
    s.tables.forEach((t) => {
      if (!!t.folded !== !!folded) return;
      into.appendChild(el("h" + level, "", t.title));
      const made = into.appendChild(t.bars ? makeBars(t) : t.chart ? makeChart(t) : makeTable(t.cols, pool(t.rows)));
      // in the article only: a long table starts at its largest rows
      if (box && !t.bars && !t.chart && window.capRows) window.capRows(made.firstChild);
    });
  }
  function addStats(into, s) {
    const stats = el("div", "wk-stats");
    s.stats.forEach((x) => {
      const card = el("div", "fl-card wk-stat");
      card.appendChild(el("span", "fl-label", x[0]));
      card.appendChild(el("b", "wk-num", x[1]));
      card.appendChild(el("span", "wk-note", x[2]));
      stats.appendChild(card);
    });
    into.appendChild(stats);
  }
  function link(id, text) {
    if (!toc) return;
    const a = el("a", "", text);
    a.href = "#" + id;
    toc.appendChild(a);
  }
  if (!W) {
    main.appendChild(el("p", "small", "The data file did not load."));
    return;
  }
  // in the reader's own time; the map page dates itself
  if (!box) document.getElementById("asof").textContent = "Counted " + new Date(W.as_of).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }).replace("Sept", "Sep") + ".";

  // The code first, with its picture; the campaign tables stay with the counting rules.
  const byId = {};
  W.sections.forEach((s) => { byId[s.id] = s; });
  // In the article the sentences carry the figures, so a part is its drawn comparison only.
  let firstSection = true;
  (parts || ["code", "work", "queue_timing", "messages", "repeats"]).forEach((id) => {
    const s = byId[id];
    if (!s) return;
    const sec = el("section", "wk-part");
    sec.id = box ? "wk-" + s.id : s.id;
    if (box) s.tables.forEach((t) => { if (t.bars && !t.folded) sec.appendChild(makeBars(t)); });
    else {
      sec.appendChild(el("h2", "wk-title", s.title));
      addStats(sec, s);
      addTables(sec, s, false, 3);
    }
    main.appendChild(sec);
    if (!firstSection) link(s.id, s.title);
    firstSection = false;
  });
  if (!rules || rules.firstChild) return;
  W.sections.forEach((s) => {
    rules.appendChild(el("h3", "", s.title));
    [s.line, s.note].forEach((text) => { if (text) rules.appendChild(el("p", "small", text.replace(/ Command: `[^`]*`\./, ""))); });
    // the article shows no card and no table outside this disclosure
    if (box && (s.id === "campaign" || s.id === "repeats")) addStats(rules, s);
    if (!box && s.id === "campaign") { addStats(rules, s); addTables(rules, s, false, 4); }
    if (box) addTables(rules, { tables: s.tables.filter((t) => { return !t.bars && !t.folded; }) }, false, 4);
    addTables(rules, s, true, 4);
  });
}
window.mountWork = mountWork;
if (document.getElementById("sections")) mountWork();
