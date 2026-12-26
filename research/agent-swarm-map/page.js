/* The sections under the map. Reads window.FLEET, window.FLOW and window.WORK (docs/SCHEMA.md):
   no number is typed in here, colours come from CSS variables. */
function initPage() {
  "use strict";
  const F = window.FLEET, FLOW = window.FLOW || {}, $ = function (id) { return document.getElementById(id); };
  if (!F || !F.top) return;
  const esc = function (s) { return String(s).replace(/[&<>"]/g, (c) => { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); };
  const fmt = function (n) { return Number(n).toLocaleString("en-US"); };
  const pct = function (a, b) { return b ? (100 * a / b).toFixed(1) + "%" : "0.0%"; };
  // round halves to even, as compare.py does in its sentences
  const whole = function (v) { const r = Math.round(v); return Math.abs(v % 1) === 0.5 && r % 2 ? r - 1 : r; };
  const html = function (id, list, each) { $(id).innerHTML = list.map(each).join(""); };
  const item = function (t) { return "<li>" + esc(t) + "</li>"; };

  // in the reader's own time
  $("asof").textContent = "Counted " + new Date(F.as_of).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }) + ".";

  // ---- how work and messages move: the channels of the map, then the ways it does not draw ----
  function renderWays() {
    const drawn = (FLOW.channels || []).map((c) => { return c.key; }), ways = FLOW.surfaces || [], split = F.compare ? F.compare.windows[1].from : "";
    const isDrawn = function (w) { return drawn.indexOf(w.key) >= 0; };
    html("ways", ways.filter(isDrawn).concat(ways.filter((w) => { return !isDrawn(w); })), (w) => {
      // an older log may have lost its first days, so its number is the later period's
      const late = w.since < split && w.n[2] !== null;
      return "<li><b>" + esc(w.label) + "</b>" + esc(w.what) + (isDrawn(w) ? "" : " " + fmt(w.n[late ? 2 : 0]) + "\u00a0since\u00a0" + (late ? split : w.since).slice(5) + ".") + "</li>";
    });
  }
  renderWays();

  // ---- two bars a row: before over after ----
  // rows: [label, before, after, note]; a side is [value, text]
  function pairs(rows, max) {
    const run = function (side, key) { return '<span class="asm-' + key + '"><i style="--v:' + (side[0] / max).toFixed(4) + '"></i>' + side[1] + "</span>"; };
    return '<ul class="asm-pairs">' + rows.map((r) => {
      return "<li><span>" + esc(r[0]).replace(/-/g, "\u2011") + (r[3] ? "<small>" + esc(r[3]) + "</small>" : "") + '</span><span class="asm-runs">' + run(r[1], "before") + run(r[2], "after") + "</span></li>";
    }).join("") + "</ul>";
  }

  // ---- what changed ----
  function renderCompare() {
    const cmp = F.compare; if (!cmp) return;
    const row = function (key) { return cmp.rows.filter((r) => { return r.key === key; })[0]; };
    const shown = [["agents_swarm", "Queue jobs"], ["agents_claude", "Claude agents"], ["agents_codex", "Codex agents"], ["messages_bus", "Bus messages"], ["turns_you", "Your messages"]].filter((s) => { return row(s[0]); });
    const max = Math.max.apply(null, shown.map((s) => { return Math.max(row(s[0]).before.per_day, row(s[0]).after.per_day); }));
    $("changed").innerHTML = pairs(shown.map((s) => {
      const a = row(s[0]).before, b = row(s[0]).after, side = function (c) { return [c.per_day, fmt(whole(c.per_day))]; };
      return [s[1], side(a), side(b), a.low <= b.per_day && b.per_day <= a.high ? "no clear change" : ""];
    }), max);

    const all = row("agents_total");
    if (all) $("changed-total").textContent = "All agents: " + cmp.windows.map((w) => { return fmt(all[w.key].n) + " in " + w.label; }).join(", ") + ".";

    const value = function (c) { return !c ? null : c.percent !== undefined ? c.percent : c.per_day; };
    $("compare").innerHTML = '<thead><tr><th scope="col">On a typical day</th>' + cmp.windows.map((w) => { return '<th scope="col">' + esc(w.label) + "</th>"; }).join("") + "</tr></thead><tbody>" + cmp.rows.filter((r) => { return r.key !== "agents_total"; }).map((r) => {
      return '<tr><th scope="row">' + esc(r.label) + "</th>" + cmp.windows.map((w) => {
        const c = r[w.key], v = value(c);
        return v === null ? '<td class="asm-none">no record</td>' : "<td>" + (c.percent !== undefined ? whole(v) + "%" : v && v < 10 ? v.toFixed(1) : fmt(whole(v))) + "</td>";
      }).join("") + "</tr>";
    }).join("") + "</tbody>";
  }
  renderCompare();

  // ---- where Claude's tokens go ----
  function renderTokenShares() {
    const both = FLOW.tokens && FLOW.tokens.periods; if (!both) return;
    const before = both.filter((p) => { return p.key === "before"; })[0], after = both.filter((p) => { return p.key === "after"; })[0];
    const charts = [["By role", "by_role", 5], ["By model", "by_model", 5], ["By team", "by_team", 5]];
    const max = Math.max.apply(null, [].concat.apply([], charts.map((c) => { return before[c[1]].concat(after[c[1]]).map((r) => { return r.percent; }); })));
    const text = function (v) { return v.toFixed(v < 10 ? 1 : 0) + "%"; };
    html("tokens", charts, (c) => {
      const had = before[c[1]], small = Math.min.apply(null, had.slice(0, 10).map((r) => { return r.percent; }));
      return "<div><h3>" + c[0] + "</h3>" + pairs(after[c[1]].slice(0, c[2]).map((r) => {
        const was = had.filter((b) => { return b.label === r.label; })[0];   // the list names ten teams: another had at most the tenth's share
        return [r.label, was ? [was.percent, text(was.percent)] : [0, "at most " + text(small)], [r.percent, text(r.percent)]];
      }), max) + "</div>";
    });
  }
  renderTokenShares();

  // ---- first-screen takeaways: one from the token shares, two from the period compare, one from what to change ----
  function renderTakeaways() {
    const T = (FLOW.tokens || {}).periods || [];
    const before = T.filter((p) => { return p.key === "before"; })[0], after = T.filter((p) => { return p.key === "after"; })[0];
    const takes = [];
    if (before && after) {
      const pct1 = function (v) { return Number(v).toFixed(1) + "%"; };
      const reread = function (p) { return (p.by_type.filter((t) => { return t.label === "Re-read from the cache"; })[0] || { percent: 0 }).percent; };
      $("token-words").textContent = "The ten busiest sessions took " + pct1(before.top10) + " of priced tokens in " + before.label +
        " and " + pct1(after.top10) + " in " + after.label + "; the twenty busiest took " + pct1(before.top20) + " and " + pct1(after.top20) +
        ". By list price, re-reads from the cache were " + pct1(reread(before)) + " of the cost before and " + pct1(reread(after)) + " after.";
      takes.push("<b>" + pct1(after.top20) + "</b> of priced Claude tokens came from the twenty busiest sessions in " + esc(after.label) +
        ", " + (after.top20 >= before.top20 ? "up from " : "down from ") + pct1(before.top20) + " in " + esc(before.label) + ".");
    }
    const cmp = F.compare || {};
    (cmp.takeaways || []).filter((t) => { return !/\byou(r)?\b/i.test(t); }).slice(0, 2).forEach((t) => {
      if (takes.length < 4) takes.push(esc(t));
    });
    const finding = ((window.WORK || {}).findings || [])[0];
    if (finding) {
      const m = /^([\d.]+%) (of [^:;]+)/.exec(finding.count_label);
      takes.push((m ? "<b>" + esc(m[1]) + "</b> " + esc(m[2]) : esc(finding.count_label)) + ": " + esc(finding.title.charAt(0).toLowerCase() + finding.title.slice(1)) + ". " + esc(finding.change));
    }
    html("takeaways", takes.slice(0, 5), (t) => { return "<li>" + t + "</li>"; });
  }
  renderTakeaways();

  // ---- what to change, from the work page's data: a leading share is set large ----
  html("next", ((window.WORK || {}).findings || []).slice(0, 4), (f) => {
    const m = /^([\d.]+%) (of [^:;]+)/.exec(f.count_label);
    return "<li>" + (m ? "<b>" + esc(m[1]) + "</b><small>" + esc(m[2]) + "</small>" : "<small>" + esc(f.count_label) + "</small>") + "<h3>" + esc(f.title) + "</h3><p>" + esc(f.change) + "</p></li>";
  });

  // ---- how it grew: a bar a week from the first week with full records, then the dates that mattered ----
  function renderTimeline() {
    let weeks = F.weeks || [], from = 0;
    while (weeks[from] && !weeks[from].complete && !weeks[from].so_far) from++;
    const full = weeks.slice(from), thin = weeks.slice(0, from), max = Math.max.apply(null, full.map((w) => { return w.count; }).concat(1));
    const split = F.compare ? F.compare.windows[1].from : "";
    const splitMs = split ? Date.parse(split + "T00:00:00Z") : NaN;
    const isQueueWeek = function (monday) {
      if (!isFinite(splitMs)) return false;
      const d = (splitMs - Date.parse(monday + "T00:00:00Z")) / 86400000;
      return d >= 0 && d < 7;
    };
    $("time-line").textContent = "Agents started each week, by its Monday; the last week so far." +
      (thin.length && full.length ? " Records before " + full[0].monday.slice(5) + " are thin: " + fmt(thin.reduce((a, w) => { return a + w.count; }, 0)) + " agents." : "") +
      (isFinite(splitMs) ? " The outlined week is when the job queue opened (" + split.slice(5) + ")." : "");
    $("time").innerHTML = '<ol class="asm-weeks">' + full.map((w) => {
      const q = isQueueWeek(w.monday), cls = (w.complete ? "" : "is-part") + (q ? " is-queue" : "");
      return "<li" + (cls ? ' class="' + cls.trim() + '"' : "") + (q ? ' aria-label="Week of ' + esc(w.monday.slice(5)) + ": job queue opened on " + esc(split.slice(5)) + '"' : "") + "><b>" + fmt(w.count) + '</b><i style="--v:' + (w.count / max).toFixed(4) + '"></i><small>' + esc(w.monday.slice(5)) + "</small></li>";
    }).join("") + '</ol><ul class="asm-dates">' + (FLOW.timeline || []).map((d) => { return "<li><b>" + esc(d.date.slice(5)) + "</b>" + esc(d.label) + "</li>"; }).join("") + "</ul>";
  }
  renderTimeline();

  // ---- details: biggest swarms of the map's period, batches without a lead apart ----
  document.querySelector('[data-period="all"]').textContent = "All, from " + F.first.slice(5);
  function renderTop(key) {
    const t = F.top[key] || F.top.all, w = F.compare && F.compare.windows.filter((x) => { return x.key === key; })[0];
    html("top", t.swarms, (s) => { return "<li><b>" + fmt(s[1]) + "</b>" + esc(s[0]) + "</li>"; });
    $("top-catchall").textContent = "A swarm is a lead session and every agent it started" + (w ? ", " + w.label : "") + "." +
      (t.batches ? " Another " + fmt(t.batched) + " agents had no lead. They form " + fmt(t.batches) + " batches; the largest are " + t.largest.map((s) => { return s[0] + " " + fmt(s[1]); }).join(", ") + "." : "");
  }
  document.querySelectorAll("[data-period]").forEach((b) => {
    if (b.getAttribute("aria-pressed") === "true") renderTop(b.dataset.period);
    b.addEventListener("click", () => { renderTop(b.dataset.period); });
  });
  window.addEventListener("hashchange", () => {
    const b = document.querySelector('[data-period][aria-pressed="true"]');
    if (b) renderTop(b.dataset.period);
  });

  html("months", F.months || [], (r) => {
    return '<tr><th scope="row">' + esc(r.month) + "</th><td>" + [fmt(r.agents), fmt(r.swarms), pct(r.alone, r.agents), pct(r.parented, r.agents), fmt(r.messages)].join("</td><td>") + "</td></tr>";
  });

  // ---- details: where instructions came from; newest first, older months hidden on narrow screens ----
  function renderInstructions() {
    const ins = F.instructions || { months: [], rows: [], limits: [] };
    const cell = function (tag, text, i) { return "<" + tag + (i > 2 ? ' class="asm-old"' : "") + ">" + text + "</" + tag + ">"; };
    $("instructions").innerHTML = '<thead><tr><th scope="col">From</th><th scope="col">Total</th>' + ins.months.slice().reverse().map((m, i) => { return cell("th", esc(m), i); }).join("") + "</tr></thead><tbody>" + ins.rows.map((row) => {
      return "<tr" + (row.relayed ? ' class="asm-relayed"' : "") + '><th scope="row">' + esc(row.label) + "</th><td>" + fmt(row.counts.reduce((a, b) => { return a + b; }, 0)) + "</td>" +
        row.counts.slice().reverse().map((c, i) => { return cell("td", fmt(c), i); }).join("") + "</tr>";
    }).join("") + "</tbody>";
    html("ins-limits", ins.limits || [], item);
  }
  renderInstructions();
  html("notes", FLOW.notes || [], item);
}
initPage();
