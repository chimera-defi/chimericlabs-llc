function initWorkPage() {
  "use strict";
  const W = window.WORK;
  const main = document.getElementById("sections"), rules = document.getElementById("rules"), toc = document.getElementById("toc");
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function makeTable(cols, rows) {
    const wrap = el("div", "asm-table-wrap");
    const t = el("table", "asm-table wk-table");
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
        const cell = el(i === 0 ? "th" : "td", word[i] ? "wk-word" : "", String(c).replace("(so far)", "(so\u00a0far)"));
        if (i === 0) cell.scope = "row";
        tr.appendChild(cell);
      });
    });
    wrap.appendChild(t);
    return wrap;
  }
  // Two bars a row, the classes of the map page's own; the last row, a count, goes to the key.
  function makeBars(t) {
    const box = el("div", "wk-bars"), keys = el("p", "asm-sub asm-when"), list = el("ul", "asm-pairs"), sides = ["asm-before", "asm-after"];
    const shares = t.rows.slice(0, -1), total = t.rows[t.rows.length - 1];
    const most = Math.max.apply(null, shares.map((r) => { return Math.max(parseFloat(r[1]), parseFloat(r[2])); }));
    sides.forEach((cls, i) => { keys.appendChild(el("span", cls, t.cols[i + 1] + ": " + total[i + 1] + " lines")); });
    shares.forEach((r) => {
      const li = el("li"), runs = el("span", "asm-runs");
      li.appendChild(el("span", "", r[0]));
      sides.forEach((cls, i) => {
        const run = el("span", cls), bar = el("i");
        bar.style.setProperty("--v", (parseFloat(r[i + 1]) / most).toFixed(4));
        run.appendChild(bar);
        run.appendChild(document.createTextNode(r[i + 1]));
        runs.appendChild(run);
      });
      li.appendChild(runs);
      list.appendChild(li);
    });
    box.appendChild(keys);
    box.appendChild(list);
    return box;
  }
  // One bar a row, the value in the second column, scaled to the largest.
  function makeChart(t) {
    const box = el("div", "wk-bars"), list = el("ul", "asm-pairs");
    const most = Math.max.apply(null, t.rows.map((r) => { return parseFloat(r[1]); }));
    t.rows.forEach((r) => {
      const li = el("li"), runs = el("span", "asm-runs"), run = el("span", "asm-after"), bar = el("i");
      bar.style.setProperty("--v", (parseFloat(r[1]) / most).toFixed(4));
      li.appendChild(el("span", "", r[0]));
      run.appendChild(bar);
      run.appendChild(document.createTextNode(r[1]));
      runs.appendChild(run);
      li.appendChild(runs);
      list.appendChild(li);
    });
    box.appendChild(list);
    return box;
  }
  // A folded table stands with the counting rules only.
  function addTables(into, s, folded) {
    s.tables.forEach((t) => {
      if (!!t.folded !== !!folded) return;
      into.appendChild(el("h3", "asm-h3", t.title));
      if (t.bars) { into.appendChild(makeBars(t)); return; }
      if (t.chart) { into.appendChild(makeChart(t)); return; }
      const keep = t.keep || t.rows.length;
      into.appendChild(makeTable(t.cols, t.rows.slice(0, keep)));
      if (t.rows.length > keep) {
        const more = el("details", "wk-more");
        more.appendChild(el("summary", "", (t.rows.length - keep) + " more"));
        more.appendChild(makeTable(t.cols, t.rows.slice(keep)));
        into.appendChild(more);
      }
    });
  }
  function addStats(into, s) {
    const stats = el("div", "wk-stats");
    s.stats.forEach((x) => {
      const card = el("article", "card elev-sm wk-stat");
      card.appendChild(el("span", "card-kicker", x[0]));
      card.appendChild(el("b", "wk-num", x[1]));
      card.appendChild(el("span", "wk-note", x[2]));
      stats.appendChild(card);
    });
    into.appendChild(stats);
  }
  function link(id, text) {
    const a = el("a", "", text);
    a.href = "#" + id;
    toc.appendChild(a);
  }
  if (!W) {
    main.appendChild(el("p", "ds-wrap ds-muted", "The data file did not load."));
    return;
  }
  // in the reader's own time
  document.getElementById("asof").textContent = "Counted " + new Date(W.as_of).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }) + ".";

  // The code first, with its picture; the campaign tables stay with the counting rules.
  const byId = {};
  W.sections.forEach((s) => { byId[s.id] = s; });
  let firstSection = true;
  ["code", "work", "queue_timing", "messages", "repeats"].forEach((id) => {
    const s = byId[id];
    if (!s) return;
    const sec = el("section", "ds-wrap ds-section");
    sec.id = s.id;
    sec.appendChild(el("h2", "ds-title", s.title));
    addStats(sec, s);
    addTables(sec, s);
    main.appendChild(sec);
    if (!firstSection) link(s.id, s.title);
    firstSection = false;
  });
  W.sections.forEach((s) => {
    rules.appendChild(el("h3", "asm-h3", s.title));
    [s.line, s.note].forEach((text) => { if (text) rules.appendChild(el("p", "asm-sub", text)); });
    if (s.id === "campaign") { addStats(rules, s); addTables(rules, s); }
    addTables(rules, s, true);
  });

}
initWorkPage();
