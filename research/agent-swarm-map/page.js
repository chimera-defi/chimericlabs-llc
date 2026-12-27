/* The article's text and pictures. Every number comes from window.FLEET, window.FLOW, window.WORK or
   window.REPLAY (docs/SCHEMA.md); the words are in index.html. */
function initPage() {
  "use strict";
  const F = window.FLEET, FLOW = window.FLOW || {};
  if (!F || !F.top || !F.compare) return;
  const $ = function (id) { return document.getElementById(id); };
  const esc = function (s) { return String(s).replace(/[&<>"]/g, (c) => { return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]; }); };
  const fmt = function (n) { return Math.round(n).toLocaleString("en-US"); };
  // a typical day can be a half: say it as it is
  const day1 = function (v) { return Number(v).toLocaleString("en-US", { maximumFractionDigits: 1 }); };
  const pct = function (a, b) { return b ? (100 * a / b).toFixed(1) + "%" : "0%"; };
  const date = window.DAY.day, words = window.DAY.text;
  const month = function (m) { return new Date(m + "-15T12:00:00Z").toLocaleString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }); };
  const range = function (label) { const d = String(label).split(" to "); return d.length === 2 ? date(d[0]) + " to " + date(d[1]) : String(label); };
  function fill(values) {
    Object.keys(values).forEach((k) => {
      document.querySelectorAll('[data-f="' + k + '"]').forEach((el) => { el.textContent = values[k]; });
    });
  }
  // a sentence that holds only while the data says so
  function when(key, holds) { document.querySelectorAll('[data-if="' + key + '"]').forEach((el) => { el.hidden = !holds; }); }

  const cmp = F.compare, row = {};
  cmp.rows.forEach((r) => { row[r.key] = r; });
  const after = cmp.windows[1], split = after.from, total = F.months.reduce((s, m) => { return s + m.agents; }, 0);
  const team = (FLOW.views || []).filter((v) => { return v.key === "team"; })[0] || { nodes: [] };
  const teams = team.nodes.slice().sort((a, b) => { return b.agents[0] - a.agents[0]; });
  const bus = (FLOW.channels || []).filter((c) => { return c.key === "bus"; })[0];
  const scripts = bus && bus.outside.filter((o) => { return /^Scripts/.test(o.label); })[0];
  const timeline = FLOW.timeline || [];
  const dated = function (re) { const t = timeline.filter((x) => { return re.test(x.label); })[0]; return t ? date(t.date) : ""; };
  const surface = (FLOW.surfaces || []).filter((s) => { return s.key === "bus"; })[0];
  const top = F.top.all, last = F.months[F.months.length - 1], prev = F.months[F.months.length - 2] || last;
  const a = function (k, w) { return row[k][w]; };

  // a share just under or over four fifths is said in words; any other as a percentage
  function part(n, of) {
    const s = n / of;
    return s >= 0.75 && s < 0.8 ? "nearly four out of every five" : s >= 0.8 && s < 0.85 ? "more than four out of every five" : pct(n, of) + " of";
  }
  fill({
    from: date(split), to: date(after.to || split), days: Math.round(after.days), queuePart: part(a("agents_swarm", "after").n, a("agents_total", "after").n),
    youAfter: day1(a("turns_you", "after").per_day), youBefore: day1(a("turns_you", "before").per_day),
    total: fmt(total), first: date(F.first) + " " + String(F.first).slice(0, 4), asOf: date(F.as_of) + " " + String(F.as_of).slice(0, 4),
    totalBefore: day1(a("agents_total", "before").per_day), totalAfter: day1(a("agents_total", "after").per_day),
    claudeBefore: day1(a("agents_claude", "before").per_day), claudeAfter: day1(a("agents_claude", "after").per_day),
    claudeNBefore: fmt(a("agents_claude", "before").n), claudeNAfter: fmt(a("agents_claude", "after").n),
    codexBefore: day1(a("agents_codex", "before").per_day), codexAfter: day1(a("agents_codex", "after").per_day),
    codexNBefore: fmt(a("agents_codex", "before").n), codexNAfter: fmt(a("agents_codex", "after").n),
    busBefore: day1(a("messages_bus", "before").per_day), busAfter: day1(a("messages_bus", "after").per_day),
    scriptsBefore: a("bus_scripts", "before").percent + "%", scriptsAfter: a("bus_scripts", "after").percent + "%",
    appDate: dated(/Claude app/), mergerDate: dated(/merges/),
    bigTeam: teams[0] ? teams[0].label + (teams[0].label.indexOf(",") > 0 ? "," : "") : "", bigTeamN: teams[0] ? fmt(teams[0].agents[0]) : "", dot: window.MAP_DOT || "",
    largest: fmt(top.swarms[0][1]), batched: fmt(top.batched), batches: fmt(top.batches),
    busN: bus ? fmt(bus.n[0]) : "", busScripts: scripts ? fmt(scripts.out[0]) : "", busSince: surface ? date(surface.since) : "",
    lastMonth: month(last.month).split(" ")[0], lastMonthN: fmt(last.agents), prevMonthN: fmt(prev.agents)
  });
  when("quieter", a("turns_you", "after").per_day > a("turns_you", "before").per_day);
  when("mostQueue", a("agents_swarm", "after").n > a("agents_total", "after").n / 2);
  when("claudeSplit", a("agents_claude", "after").per_day > a("agents_claude", "before").per_day && a("agents_claude", "after").n < a("agents_claude", "before").n);
  when("busyDays", a("agents_claude", "before").n / cmp.windows[0].days > 1.25 * a("agents_claude", "before").per_day);
  when("codexFell", a("agents_codex", "after").per_day < a("agents_codex", "before").per_day && a("agents_codex", "after").n < a("agents_codex", "before").n);
  when("busUp", a("messages_bus", "after").per_day > a("messages_bus", "before").per_day);

  // ---- the first picture: a column a day, agent runs and jobs above, bus messages below ----
  function legend(items) { return '<ul class="chart-legend">' + items.map((i) => { return '<li><i class="' + i[0] + '"></i>' + i[1] + "</li>"; }).join("") + "</ul>"; }
  function columns(d, keys, names, label) {
    const sums = d.days.map((_x, i) => { return keys.reduce((s, k) => { return s + d[k][i]; }, 0); }), max = Math.max.apply(null, sums.concat(1));
    return '<p class="chart-cap"><span>' + label + "</span><span>tallest day " + fmt(max) + "</span></p>" +
      '<ol class="day-cols">' + d.days.map((x, i) => {
        const tip = date(x) + ": " + keys.map((k, n) => { return names[n] + " " + fmt(d[k][i]); }).join(", ");
        return "<li" + (x === split ? ' class="is-open"' : "") + ' title="' + esc(tip) + '">' + keys.map((k, n) => {
          return '<i class="s-' + k + '" style="height:' + (100 * d[k][i] / max).toFixed(3) + '%"></i>';
        }).reverse().join("") + "</li>";
      }).join("") + "</ol>";
  }
  function renderDaily() {
    const d = cmp.daily; if (!d) return;
    const runs = [["claude", "Claude"], ["codex", "Codex"], ["queue", "Queue jobs"]], mail = [["bus_automated", "From scripts and timers"], ["bus_other", "From everyone else"]];
    const axis = '<ol class="day-axis" aria-hidden="true">' + d.days.map((x, i) => { return "<li>" + (i === 0 || x === split || i === d.days.length - 1 ? "<span>" + date(x) + "</span>" : "") + "</li>"; }).join("") + "</ol>";
    const all = runs.concat(mail);
    $("daily").innerHTML = "<h3>" + (d.days.length) + " days, either side of the queue opening</h3>" +
      '<p class="small">Daily agent runs and jobs, split into Claude, Codex and queue jobs. Below, on the same days, bus messages from scripts and timers and from everyone else. The vertical line marks the day the queue opened.</p>' +
      legend(runs.map((r) => { return ["s-" + r[0], r[1]]; })) +
      columns(d, runs.map((r) => { return r[0]; }), runs.map((r) => { return r[1]; }), "Agent runs and jobs") + axis +
      legend(mail.map((r) => { return ["s-" + r[0], r[1]]; })) +
      columns(d, mail.map((r) => { return r[0]; }), mail.map((r) => { return r[1]; }), "Bus messages") + axis +
      '<div class="sr"><table><caption>The same days as numbers</caption><tr><th>Day</th>' + all.map((r) => { return "<th>" + r[1] + "</th>"; }).join("") + "</tr>" +
      d.days.map((x, i) => { return "<tr><th>" + date(x) + "</th>" + all.map((r) => { return "<td>" + fmt(d[r[0]][i]) + "</td>"; }).join("") + "</tr>"; }).join("") + "</table></div>";
  }
  renderDaily();

  function renderCompare() {
    const value = function (c) { return !c ? "no record" : c.percent !== undefined ? c.percent + "%" : day1(c.per_day); };
    const name = function (w) { return date(w.from) + " to " + date(w.to); };
    $("compare").innerHTML = '<thead><tr><th scope="col">On a typical day</th>' + cmp.windows.map((w) => { return '<th scope="col">' + name(w) + "</th>"; }).join("") + "</tr></thead><tbody>" +
      cmp.rows.map((r) => { return '<tr><th scope="row">' + esc(r.label) + "</th>" + cmp.windows.map((w) => { return "<td>" + value(r[w.key]) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody>";
  }
  renderCompare();

  // ---- one bar a row, true to value; an upper or lower bound is drawn as a range ----
  // rows: [label, [[value, text, class, atMost]]]
  function bars(rows, max) {
    return '<ul class="bars">' + rows.map((r) => {
      return "<li><span>" + esc(r[0]) + '</span><span class="runs">' + r[1].map((s) => {
        return '<span class="run ' + s[2] + '"><span class="track"><i style="width:' + (100 * s[0] / max).toFixed(3) + '%"></i></span><b>' + esc(s[1]) + "</b></span>";
      }).join("") + "</span></li>";
    }).join("") + "</ul>";
  }
  window.pageBars = bars;

  // the five largest, each told by its team, the work most of it did and its days; session names mean nothing here.
  // An agent counts for the team it worked for, so one swarm can have rows in several teams: name one only when
  // it holds more than half.
  const WORKED = { build: "builds", review: "reviews", scan: "scans", land: "landing jobs", plan: "plans", chat: "chat", "x-sub": "helper agents" };
  function renderTop() {
    const list = top.swarms.slice(0, 5), found = {};
    team.nodes.forEach((n) => { ((n.swarms || [])[0] || []).forEach((w) => { (found[w[0]] = found[w[0]] || []).push({ team: n.label, n: w[1], jobs: w[2] || {}, from: w[3], to: w[4] }); }); });
    const told = function (s) {
      const rows = (found[s[0]] || []).filter((r) => { return r.n <= s[1]; });
      const best = rows.slice().sort((a, b) => { return b.n - a.n; })[0], jobs = {};
      if (!best) return "A lead and its helpers";
      let seen = 0, from = best.from, to = best.to;
      rows.forEach((r) => {
        seen += r.n;
        if (r.from && r.from < from) from = r.from;
        if (r.to > to) to = r.to;
        Object.keys(r.jobs).forEach((k) => { jobs[k] = (jobs[k] || 0) + r.jobs[k]; });
      });
      const most = seen * 2 > s[1] ? Object.keys(jobs).sort((a, b) => { return jobs[b] - jobs[a]; })[0] : "";
      return (best.n * 2 > s[1] ? best.team : "Work for several teams") + (WORKED[most] ? ", mostly " + WORKED[most] : "") + (from ? ", " + (from === to ? date(from) : date(from) + " to " + date(to)) : "");
    };
    $("top").innerHTML = bars(list.map((s) => { return [told(s), [[s[1], fmt(s[1]), "is-ink"]]]; }), list.length ? list[0][1] : 1);
  }
  renderTop();

  // ---- who sent messages to whom: what each team put on the bus and took off it ----
  function renderRoutes() {
    if (!bus) return;
    const sent = function (n) { return ((n.channels.bus || {}).out || [0])[0]; }, got = function (n) { return ((n.channels.bus || {}).in || [0])[0]; };
    const list = team.nodes.map((n) => { return { label: n.label, out: sent(n), in: got(n) }; }).filter((t) => { return t.out || t.in; }).sort((x, y) => { return y.out + y.in - x.out - x.in; });
    const shown = list.slice(0, 10), rest = list.slice(10);
    const sum = function (l, k) { return l.reduce((s, t) => { return s + t[k]; }, 0); };
    if (rest.length) shown.push({ label: "The other " + rest.length + " teams", out: sum(rest, "out"), in: sum(rest, "in") });
    const outside = bus.outside.map((o) => { return { label: o.label, out: o.out[0], in: o.in[0] }; }).sort((x, y) => { return y.out + y.in - x.out - x.in; });
    const max = Math.max.apply(null, shown.concat(outside).map((t) => { return Math.max(t.out, t.in); }));
    const draw = function (l) {
      return bars(l.map((t) => { return [t.label, [[t.out, "sent " + fmt(t.out), "is-ink"], [t.in, "received " + fmt(t.in), "is-line"]]]; }), max);
    };
    $("routes").innerHTML = legend([["k-ink", "Sent: team to bus"], ["k-line", "Received: bus to team"]]) +
      '<div class="routes"><div><h4>Teams</h4>' + draw(shown) + "</div><div><h4>Senders with no team</h4>" + draw(outside) + "</div></div>";
  }
  renderRoutes();

  // ---- where Claude's estimated cost went ----
  function renderTokenShares() {
    const both = (FLOW.tokens || {}).periods || [];
    const was = both.filter((p) => { return p.key === "before"; })[0], now = both.filter((p) => { return p.key === "after"; })[0];
    if (!was || !now) return;
    const by = function (p, key, label) { return p[key].filter((r) => { return r.label === label; })[0]; };
    fill({ top20After: now.top20.toFixed(1) + "%", top20Before: was.top20.toFixed(1) + "%", afterLabel: range(now.label),
      leadShare: (by(now, "by_role", "Lead sessions") || { percent: 0 }).percent.toFixed(1) + "%",
      advisorShare: (by(now, "by_role", "Advisor calls") || { percent: 0 }).percent.toFixed(1) + "%" });
    when("busiest", now.top20 > 50);
    const reread = function (p) { return (by(p, "by_type", "Re-read from the cache") || { percent: 0 }).percent.toFixed(1) + "%"; };
    fill({ rereadBefore: reread(was), rereadAfter: reread(now), top10Before: was.top10.toFixed(1) + "%", top10After: now.top10.toFixed(1) + "%" });
    // "All others" is the data's own pool of small projects: it goes into the one pooled row
    const pooled = function (r) { return r.label !== "All others"; };
    const groups = [["By team", "by_team", 8, "shares"], ["By role", "by_role", 99, "shares-more"], ["By model", "by_model", 99, "shares-more"]];
    const max = Math.max.apply(null, [].concat.apply([], groups.map((g) => { return was[g[1]].concat(now[g[1]]).map((r) => { return r.percent; }); })).concat(1));
    const side = function (p, r, cls) {
      const got = by(p, r, cls[1]);
      if (got) return [got.percent, got.percent.toFixed(1) + "%", cls[0]];
      // the list is cut at its smallest share: a name it lacks had at most that
      const most = Math.min.apply(null, p[r].map((x) => { return x.percent; }));
      return [most, "at most " + most.toFixed(1) + "%", cls[0] + " is-range"];
    };
    const key = legend([["k-line", range(was.label)], ["k-ink", range(now.label)]]), out = { shares: key, "shares-more": key };
    groups.forEach((g) => {
      const list = now[g[1]].filter(pooled).sort((x, y) => { return y.percent - x.percent; }), shown = list.slice(0, g[2]), rest = now[g[1]].filter((r) => { return shown.indexOf(r) < 0; });
      const rows = shown.map((r) => { return [r.label, [side(was, g[1], ["is-line", r.label]), side(now, g[1], ["is-ink", r.label])]]; });
      if (rest.length) {
        const sum = function (p) { return p[g[1]].filter((r) => { return !shown.some((s) => { return s.label === r.label; }); }).reduce((s, r) => { return s + r.percent; }, 0); };
        rows.push(["All other teams", [[sum(was), sum(was).toFixed(1) + "%", "is-line"], [sum(now), sum(now).toFixed(1) + "%", "is-ink"]]]);
      }
      out[g[3]] += "<h4>" + g[0] + "</h4>" + bars(rows, max);
    });
    Object.keys(out).forEach((id) => { $(id).innerHTML = out[id]; });
  }
  renderTokenShares();

  // ---- raw tokens a day by provider, from the replay's file ----
  window.drawProviders = function () {
    const D = window.REPLAY, el = $("providers");
    if (!D || !el || el.firstChild) return;
    const used = D.days.map(() => { return {}; }), sums = {};
    D.usage.forEach((u) => { used[u[0]][u[1]] = u[2]; sums[u[1]] = (sums[u[1]] || 0) + u[2]; });
    const names = Object.keys(sums).sort((x, y) => { return sums[y] - sums[x]; });
    const main = names.slice(0, 3), series = main.concat(names.length > 3 ? ["All other providers"] : []);
    const value = function (d, n) { return n < 3 ? used[d][series[n]] || 0 : names.slice(3).reduce((s, p) => { return s + (used[d][p] || 0); }, 0); };
    const max = Math.max.apply(null, D.days.map((_x, d) => { return series.reduce((s, _n, n) => { return s + value(d, n); }, 0); }).concat(1));
    // the same colour for a provider as the replay gives it
    const hue = function (n) { return n === "All other providers" ? "pv-rest" : "pv-" + n.toLowerCase().replace(/ /g, "-"); };
    const big = function (n) { return n >= 1e9 ? (n / 1e9).toFixed(1) + " billion" : n >= 1e6 ? (n / 1e6).toFixed(0) + " million" : fmt(n); };
    el.innerHTML = legend(series.map((n, i) => { return [hue(n), esc(n)]; })) + '<p class="chart-cap"><span>Tokens a day</span><span>tallest day ' + big(max) + "</span></p>" +
      '<ol class="day-cols day-cols--thin" role="img" aria-label="' + esc("Tokens a day by provider, " + date(D.days[0]) + " to " + date(D.days[D.days.length - 1]) + ". " + names.map((p) => { return p + " " + big(sums[p]); }).join(", ")) + '">' +
      D.days.map((x, d) => {
        return '<li title="' + esc(date(x) + ": " + (series.map((n, i) => { return value(d, i) ? n + " " + big(value(d, i)) : ""; }).filter(Boolean).join(", ") || "no measure")) + '">' +
          series.map((n, i) => { return '<i class="' + hue(n) + '" style="height:' + (100 * value(d, i) / max).toFixed(3) + '%"></i>'; }).reverse().join("") + "</li>";
      }).join("") + "</ol>" + '<p class="chart-cap"><span>' + date(D.days[0]) + "</span><span>" + date(D.days[D.days.length - 1]) + "</span></p>";
    fill({ replayFrom: date(D.days[0]) });
    // why a group has no line: the local data keeps a letter per group, the public build only the totals
    const why = { d: 0, s: 0, n: 0, u: 0 };
    if (D.unlinked) D.unlinked.split("").forEach((c) => { if (c in why) why[c]++; });
    else if (D.unlinked_totals) Object.keys(why).forEach((c) => { why[c] = (D.unlinked_totals[c] || [0])[0]; });
    fill({ loneAll: fmt(why.d + why.s + why.n + why.u), loneAlone: fmt(why.d), loneStarted: fmt(why.s), loneSender: fmt(why.n), loneUnknown: fmt(why.u) });
    when("lone", why.d + why.s + why.n + why.u > 0);
  };

  // ---- how it grew ----
  function renderWeeks() {
    let weeks = F.weeks || [], from = 0;
    while (weeks[from] && !weeks[from].complete && !weeks[from].so_far) from++;
    const list = weeks.slice(from), max = Math.max.apply(null, list.map((w) => { return w.count; }).concat(1));
    const queueWeek = function (monday) { const d = (Date.parse(split + "T00:00:00Z") - Date.parse(monday + "T00:00:00Z")) / 86400000; return d >= 0 && d < 7; };
    $("time").innerHTML = '<ol class="asm-weeks">' + list.map((w) => {
      const q = queueWeek(w.monday);
      return '<li class="' + (w.complete ? "" : "is-part") + (q ? " is-queue" : "") + '"><b>' + fmt(w.count) + '</b><span class="track"><i style="--v:' + (w.count / max).toFixed(4) + '"></i></span><small>' + date(w.monday) +
        (q ? "<em>queue opened</em>" : "") + (w.complete ? "" : "<em>so far</em>") + "</small></li>";
    }).join("") + "</ol>";
    $("dates").innerHTML = timeline.map((t) => { return "<li><b>" + date(t.date) + "</b> " + esc(words(t.label)) + "</li>"; }).join("");
  }
  renderWeeks();

  // ---- the ways agents pass work, as the map counts them ----
  $("ways").innerHTML = (FLOW.surfaces || []).map((s) => {
    const name = s.key === "crss" ? "Session commands (crss send)" : s.label;
    return "<li><strong>" + esc(name) + "</strong> " + esc(s.what) + " " + fmt(s.n[0]) + " " + esc(s.unit) + " since " + date(s.since) + ".</li>";
  }).join("");

  // ---- a long counting table shows its largest rows; the rest are one summed row until asked for ----
  let cuts = 0;
  window.capRows = function (table) {
    const body = table.tBodies[0], every = body ? Array.prototype.slice.call(body.rows) : [];
    // a "Total" row is not one of the largest rows: it is never cut and stays last
    const total = every.filter((r) => { return r.cells[0].textContent.trim() === "Total"; });
    const rows = every.filter((r) => { return total.indexOf(r) < 0; });
    if (rows.length <= 7) return;
    const COUNT = /^\d[\d,]*$/, read = function (r, i) { return r.cells[i].textContent.trim(); };
    const num = function (t) { return Number(t.replace(/,/g, "")) || 0; };
    const heads = Array.prototype.map.call(table.tHead.rows[0].cells, (c) => { return c.textContent; });
    const size = heads.findIndex((_h, i) => { return i > 0 && rows.every((r) => { return COUNT.test(read(r, i)); }); });
    if (size < 0) return;
    const kept = rows.slice().sort((x, y) => { return num(read(y, size)) - num(read(x, size)); }).slice(0, 5);
    const cut = rows.filter((r) => { return kept.indexOf(r) < 0; });
    cut.forEach((r) => { r.classList.add("is-cut"); });
    // shares, medians and percentiles do not add up: those cells stay empty
    const sums = heads.map((h, i) => {
      if (!i || /%|median|p90|minutes/i.test(h) || !cut.every((r) => { return COUNT.test(read(r, i)); })) return "";
      return fmt(cut.reduce((s, r) => { return s + num(read(r, i)); }, 0));
    });
    const sum = body.insertRow();
    sum.className = "is-sum";
    heads.forEach((h, i) => {
      const cell = sum.appendChild(document.createElement(i ? "td" : "th"));
      cell.textContent = i ? sums[i] : fmt(cut.length) + " more";
      cell.className = rows[0].cells[i].className;
      cell.dataset.label = h;
      if (!i) cell.scope = "row";
    });
    total.forEach((r) => { body.appendChild(r); });
    body.id = body.id || "cut-rows-" + (++cuts);
    const more = document.createElement("button"), all = "Show all " + fmt(rows.length) + " rows";
    more.type = "button";
    more.className = "fl-btn asm-more";
    more.textContent = all;
    more.setAttribute("aria-expanded", "false");
    more.setAttribute("aria-controls", body.id);
    more.addEventListener("click", () => {
      const open = more.getAttribute("aria-expanded") !== "true";
      more.setAttribute("aria-expanded", String(open));
      more.textContent = open ? "Show 5 rows" : all;
      table.classList.toggle("is-all", open);
    });
    table.parentNode.after(more);
  };

  // ---- the counting tables ----
  const cells = function (labels, values) { return values.map((v, i) => { return (i ? "<td" : '<th scope="row"') + ' data-label="' + esc(labels[i]) + '">' + v + (i ? "</td>" : "</th>"); }).join(""); };
  $("months").innerHTML = F.months.map((r) => {
    return "<tr>" + cells(["Month", "Runs and jobs", "Swarms", "% alone", "% started by another agent", "Messages"], [esc(words(r.month)), fmt(r.agents), fmt(r.swarms), pct(r.alone, r.agents), pct(r.parented, r.agents), fmt(r.messages)]) + "</tr>";
  }).join("");
  const ins = F.instructions || { months: [], rows: [], limits: [] };
  const labels = ["From", "Total"].concat(ins.months.slice().reverse().map(words));
  $("instructions").innerHTML = "<thead><tr>" + labels.map((l) => { return '<th scope="col">' + esc(l) + "</th>"; }).join("") + "</tr></thead><tbody>" + ins.rows.map((r) => {
    return "<tr>" + cells(labels, [esc(r.label), fmt(r.counts.reduce((s, c) => { return s + c; }, 0))].concat(r.counts.slice().reverse().map(fmt))) + "</tr>";
  }).join("") + "</tbody>";
  window.capRows($("instructions"));
  const items = function (l) { return (l || []).map((t) => { return "<li>" + esc(words(String(t).replace(/( of [\d,]+) agents have no/, (_m, of) => { return of + " runs and jobs have no"; }))) + "</li>"; }).join(""); };
  $("ins-limits").innerHTML = items(ins.limits);
  $("notes").innerHTML = items(FLOW.notes);

  // the period buttons name their days
  document.querySelectorAll(".seg [data-period]").forEach((b) => {
    const p = (FLOW.periods || []).filter((x) => { return x.key === b.dataset.period; })[0];
    if (p && b.dataset.period !== "all") b.textContent = range(p.label);
    else b.textContent = "All, from " + date(F.first);
  });

  // ---- the sentences that quote the work file, once it has come ----
  window.fillWork = function () {
    const W = window.WORK; if (!W) return;
    const s = {};
    W.sections.forEach((x) => { s[x.id] = x; });
    const table = function (id, re) { return s[id].tables.filter((t) => { return re.test(t.title); })[0]; };
    const match = function (text, re) { const m = re.exec(text || ""); return m ? m[1] : ""; };
    const stat = function (id, i) { return s[id].stats[i]; };
    const minutes = function (t) { return t.replace(/\.0(?=\b)/g, "").replace(/ min\b/, " minutes"); };
    if (s.code) {
      const who = table("code", /commits named$/), of = function (n, i) { const r = who.rows.filter((x) => { return x[0] === n; })[0]; return r ? r[i] : "0%"; };
      const since = match(s.code.line + " " + s.code.note, /since (\d{4}-\d\d)/);
      fill({ lines: stat("code", 0)[1], landings: stat("code", 1)[1], repos: match(stat("code", 1)[2], /([\d,]+) repos/), codeSince: since ? month(since) : "",
        dsAfter: of("DeepSeek", 2), clAfter: of("Claude", 2), clBefore: of("Claude", 1) });
    }
    if (s.work) {
      const types = table("work", /^By type/), col = function (re) { return types.cols.findIndex((c) => { return re.test(c); }); };
      const usable = col(/usable/), landed = col(/landed/), jobs = col(/^Jobs/);
      const build = types.rows.filter((r) => { return r[0] === "build"; })[0];
      const never = match(s.work.note, /less ([\d,]+) the queue never marked done/);
      const older = match(s.work.note, /plus ([\d,]+) older ones/);
      const kind = (FLOW.views || []).filter((v) => { return v.key === "kind"; })[0];
      const mapJobs = kind ? kind.nodes.filter((n) => { return /^q-/.test(n.key); }).reduce((t, n) => { return t + n.agents[0]; }, 0) : 0;
      fill({ jobs: stat("work", 0)[1], attempts: match(stat("work", 0)[2], /([\d,]+) attempts/), unusable: stat("work", 1)[1],
        unusableN: match(stat("work", 1)[2], /([\d,]+) attempts/), unusableHours: match(stat("work", 1)[2], /([\d,]+) hours/),
        landedFloor: build ? build[landed] : "", mapJobs: fmt(mapJobs), neverDone: never, mapOlder: older });
      when("mapOlder", !!older);
      when("mapJobs", never && mapJobs);
      $("by-type").innerHTML = legend([["k-ink", "Usable"], ["k-accent", "Landed, at least"], ["k-range", "No landing on record"]]) + bars(types.rows.map((r) => {
        const got = [[parseFloat(r[usable]), r[usable] + " usable", "is-ink"]];
        const floor = parseFloat(r[landed]);
        if (floor >= 0) got.push([parseFloat(r[usable]), "at least " + r[landed] + " landed", "is-floor\" style=\"--floor:" + (floor / parseFloat(r[usable])).toFixed(4)]);
        return [r[0] + ", " + r[jobs] + " jobs", got];
      }), 100);
    }
    if (s.queue_timing) {
      fill({ waitMedian: minutes(stat("queue_timing", 1)[1]), waitP90: minutes(match(stat("queue_timing", 1)[2], /p90 ([\d.,]+ min)/)) });
      const queued = match(stat("queue_timing", 0)[2], /queued (\d{4}-\d\d-\d\d)/);
      if (queued) fill({ queuedFrom: date(queued) });
      when("queuedFrom", !!queued);
    }
    fill({ countedTo: date(W.as_of) });
    if (s.messages) fill({ scriptsAll: stat("messages", 1)[1] });
    if (s.messages) when("mostlyAuto", parseFloat(stat("messages", 1)[1]) > 25);
    if (s.repeats) { const idle = stat("repeats", 2); fill({ idleShare: idle[1], idleDetail: words(idle[2]) }); }
    fill({ reviewShare: a("review_share", "after").percent + "%", landShare: a("landing_share", "after").percent + "%" });
  };
}
initPage();
