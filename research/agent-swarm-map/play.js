function initReplay() {
  'use strict';
  const D = window.REPLAY, $ = function (id) { return document.getElementById(id); };
  // a record with c stands for c groups alike; they follow the others, so the links' indices hold
  const groups = [];
  D.groups.forEach((g) => { for (let i = 0; i < (g.c || 1); i++) groups.push(g); });
  const N = D.days.length, E = groups.length;
  const fmt = function (n) { return Math.round(n).toLocaleString('en-US'); };
  const big = function (n) { return n >= 1e9 ? (n / 1e9).toFixed(1) + ' B' : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e8 ? 0 : 1) + ' M' : fmt(n); };
  const short = function (d) { return d.slice(5); };

  // per group: agents so far and agents open, by day; read from the per-group, per-day counts
  // the research projects share one cluster, as on the map
  const research = D.teams.map((name) => { return /^Research (project [A-Z]|projects|branch integration)$/.test(name); }), one = research.indexOf(true);
  const teamNames = D.teams.map((name, t) => { return t === one ? 'Research' : name; });
  const team = groups.map((g) => { return research[g.t] ? one : g.t; });
  const born = new Int16Array(E), last = new Int16Array(E), size = new Int32Array(E);
  const addEv = [], openEv = [];
  for (let d = 0; d <= N; d++) { addEv.push([]); openEv.push([]); }
  groups.forEach((g, gi) => {
    born[gi] = g.b; last[gi] = g.e; size[gi] = g.n;
    g.s.forEach((e) => { addEv[e[0]].push([gi, e[1]]); });
    g.o.forEach((e) => { openEv[e[0]].push([gi, e[1]]); });
  });
  const cum = [], act = [], run = new Int32Array(E);
  for (let d = 0; d < N; d++) {
    addEv[d].forEach((e) => { run[e[0]] += e[1]; });
    const open = new Int32Array(E);
    openEv[d].forEach((e) => { open[e[0]] = e[1]; });
    cum.push(run.slice()); act.push(open);
  }
  let total = 0; for (let gi = 0; gi < E; gi++) total += size[gi];
  const links = []; for (let d = 0; d < N; d++) links.push([]);
  let pairs = new Map(), neigh = new Map();
  D.links.forEach((l) => {
    links[l[0]].push(l);
    const a = Math.min(l[1], l[2]), b = Math.max(l[1], l[2]), k = a * E + b;
    let p = pairs.get(k); if (!p) { p = { a: a, b: b, n: 0, first: l[0] }; pairs.set(k, p); }
    p.n += l[3];
    [[a, b], [b, a]].forEach((e) => { if (!neigh.has(e[0])) neigh.set(e[0], new Set()); neigh.get(e[0]).add(e[1]); });
  });
  pairs = Array.from(pairs.values());

  // teams: the largest get a colour of their own
  const teamAgents = D.teams.map(() => { return 0; });
  team.forEach((t, g) => { if (t >= 0) teamAgents[t] += size[g]; });
  const order = teamAgents.map((_n, i) => { return i; }).filter((i) => { return teamAgents[i]; }).sort((a, b) => { return teamAgents[b] - teamAgents[a]; });
  // ten token hues, each used twice: the second of a pair gets a ring round its dot, so all 20 teams differ
  const TEAM_HUES = 10;
  const light = matchMedia('(prefers-color-scheme: light)');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  function colour(t) {
    const i = order.indexOf(t);
    if (i < 0) return css('--ds-muted');
    return css('--replay-team-' + (i % TEAM_HUES));
  }
  const ringed = function (t) { return order.indexOf(t) >= TEAM_HUES; };
  // weighted median: half the weight lies on each side, so a label lands in the middle of its cloud
  function median(v, w) {
    let idx = v.map((_x, i) => { return i; }).sort((a, b) => { return v[a] - v[b]; }), half = w.reduce((s, x) => { return s + x; }, 0) / 2, acc = 0;
    for (let k = 0; k < idx.length; k++) { acc += w[idx[k]]; if (acc >= half) return v[idx[k]]; }
    return v[idx[idx.length - 1]];
  }

  // places: fixed for the whole period, so growth reads as growth
  const R = function (n) { return n ? 1.5 + Math.sqrt(n) * 0.95 : 0; };
  const X = new Float32Array(E), Y = new Float32Array(E), rad = new Float32Array(E);
  function layout() {
    const teams = D.teams.map(() => { return []; }), loose = [];
    const ids = Array.from({ length: E }, (_x, i) => { rad[i] = R(size[i]); return i; }).sort((a, b) => { return born[a] - born[b]; });
    ids.forEach((g) => { (teams[team[g]] || loose).push(g); });
    // each team's cloud needs room for its dots; the largest takes the middle, the rest ring round it
    const span = teams.map((list) => { return Math.sqrt(list.reduce((s, g) => { return s + Math.pow(rad[g] + 1.2, 2); }, 0) * 1.25); });
    // pack the clouds: largest in the middle, each next one as near the middle as it fits
    const anchor = [], placed = [];
    order.forEach((t) => {
      const r = span[t] + 4;
      for (let far = 0; !anchor[t]; far += 8) {
        for (let k = 0; k < 48 && !anchor[t]; k++) {
          const a = k * 2.399963, x = Math.cos(a) * far * 1.25, y = Math.sin(a) * far;
          if (placed.every((c) => { return Math.hypot(c[0] - x, c[1] - y) >= c[2] + r; })) { anchor[t] = [x, y]; placed.push([x, y, r]); }
        }
      }
    });
    teams.concat([loose]).forEach((list, t) => {
      let at = anchor[t] || [0, 0], area = 0;
      list.forEach((g, k) => {
        area += Math.pow(rad[g] + 1.2, 2);
        const r = Math.sqrt(area * 1.15), th = k * 2.399963;
        X[g] = at[0] + r * Math.cos(th); Y[g] = at[1] + r * Math.sin(th);
      });
    });
    const CELL = 14, STEPS = 60;
    for (let step = 0; step < STEPS; step++) {
      const cool = 1 - step / STEPS;
      pairs.forEach((p) => {
        const dx = X[p.b] - X[p.a], dy = Y[p.b] - Y[p.a], len = Math.hypot(dx, dy) || 1;
        const f = (len - rad[p.a] - rad[p.b] - 26) / len * 0.03 * Math.min(3, 1 + Math.log(p.n)) * cool;
        const wa = 1 / Math.sqrt(neigh.get(p.a).size), wb = 1 / Math.sqrt(neigh.get(p.b).size);
        X[p.a] += dx * f * wa; Y[p.a] += dy * f * wa; X[p.b] -= dx * f * wb; Y[p.b] -= dy * f * wb;
      });
      for (let g = 0; g < E; g++) {
        const home = anchor[team[g]] || [0, 0], pull = neigh.has(g) ? 0.002 : 0.012;
        X[g] += (home[0] - X[g]) * pull * cool; Y[g] += (home[1] - Y[g]) * pull * cool;
      }
      // push overlapping dots apart; a wide dot is listed in every cell it covers
      const grid = new Map();
      for (let g = 0; g < E; g++) {
        const gx = Math.floor(X[g] / CELL), gy = Math.floor(Y[g] / CELL);
        for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
          const near = grid.get((gx + i) * 8192 + gy + j);
          if (near) for (let k = 0; k < near.length; k++) {
            const h = near[k], dx = X[g] - X[h], dy = Y[g] - Y[h], need = rad[g] + rad[h] + 1.4, sq = dx * dx + dy * dy;
            if (sq < need * need) {
              const len = Math.sqrt(sq) || 0.01, push = (need - len) / len, w = rad[h] * rad[h] / (rad[g] * rad[g] + rad[h] * rad[h]);
              X[g] += dx * push * w; Y[g] += dy * push * w; X[h] -= dx * push * (1 - w); Y[h] -= dy * push * (1 - w);
            }
          }
        }
        const cover = Math.floor(rad[g] / CELL);
        for (let i = -cover; i <= cover; i++) for (let j = -cover; j <= cover; j++) {
          const key = (gx + i) * 8192 + gy + j, cell = grid.get(key);
          if (cell) cell.push(g); else grid.set(key, [g]);
        }
      }
    }
  }
  layout();

  // drawing
  let canvas = $('swarm'), ctx = canvas.getContext('2d'), W = 0, H = 0, view = { k: 1, x: 0, y: 0 };
  let at = N, playing = false, fast = false, focus = -1, hover = -1, since = 0;
  const shownR = new Float32Array(E), shownA = new Float32Array(E);
  const css = function (v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); };
  function fit() {
    const box = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    W = box.width; H = box.height; canvas.width = W * dpr; canvas.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    for (let g = 0; g < E; g++) { x0 = Math.min(x0, X[g] - rad[g]); x1 = Math.max(x1, X[g] + rad[g]); y0 = Math.min(y0, Y[g] - rad[g]); y1 = Math.max(y1, Y[g] + rad[g]); }
    view.k = Math.min((W - 8) / (x1 - x0), (H - 8) / (y1 - y0));
    view.x = W / 2 - view.k * (x0 + x1) / 2; view.y = H / 2 - view.k * (y0 + y1) / 2;
  }
  const px = function (g) { return view.x + view.k * X[g]; }, py = function (g) { return view.y + view.k * Y[g]; };
  function target(g) {
    const whole = at >= N, n = whole ? size[g] : cum[at][g];
    const open = whole ? n : act[at][g];
    let a = !n ? 0 : open ? 0.95 : light.matches ? 0.28 : 0.18;
    if (focus >= 0 && team[g] !== focus) a *= 0.12;
    return [R(n), a];
  }
  function line(a, b, alpha, width, stroke) {
    const x1 = px(a), y1 = py(a), x2 = px(b), y2 = py(b);
    if (focus >= 0 && team[a] !== focus && team[b] !== focus) alpha *= 0.1;
    ctx.globalAlpha = alpha; ctx.lineWidth = width; ctx.strokeStyle = stroke;
    ctx.beginPath(); ctx.moveTo(x1, y1);
    ctx.quadraticCurveTo((x1 + x2) / 2 - (y2 - y1) * 0.14, (y1 + y2) / 2 + (x2 - x1) * 0.14, x2, y2); ctx.stroke();
  }
  let labelBoxes = [];
  function markCss(t) { const c = colour(t); return 'background:' + c + (ringed(t) ? ';box-shadow:0 0 0 2px ' + css('--color-bg') + ',0 0 0 3.5px ' + c : ''); }
  function draw(now) {
    let whole = at >= N, moving = false, text = css('--color-text'), bg = css('--color-bg');
    ctx.clearRect(0, 0, W, H);
    pairs.forEach((p) => { if (whole || p.first <= at) line(p.a, p.b, whole ? Math.min(0.42, 0.1 + Math.log(p.n) / 14) : 0.07, 0.7, text); });
    if (!whole) links[at].forEach((l) => { line(l[1], l[2], 0.75, 0.8 + Math.min(2.4, Math.log(l[3]) / 2), text); });
    const age = since && !calm.matches ? Math.max(0, Math.min(1, (now - since) / 600)) : 1;
    for (let g = 0; g < E; g++) {
      const t = target(g);
      shownR[g] += (t[0] - shownR[g]) * (calm.matches ? 1 : 0.2); shownA[g] += (t[1] - shownA[g]) * (calm.matches ? 1 : 0.14);
      if (Math.abs(t[0] - shownR[g]) > 0.05 || Math.abs(t[1] - shownA[g]) > 0.01) moving = true;
      const r = shownR[g] * view.k;
      if (r < 0.2 || shownA[g] < 0.02) continue;
      ctx.globalAlpha = shownA[g]; ctx.fillStyle = colour(team[g]);
      ctx.beginPath(); ctx.arc(px(g), py(g), Math.max(0.8, r), 0, 6.2832); ctx.fill();
      if (ringed(team[g]) && r > 0.2) { ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(px(g), py(g), r + 2.5, 0, 6.2832); ctx.stroke(); }
      if (!whole && born[g] === at && age < 1) {
        ctx.globalAlpha = 1 - age; ctx.strokeStyle = colour(team[g]); ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(px(g), py(g), r + 2 + age * 12, 0, 6.2832); ctx.stroke(); moving = true;
      }
      if (g === hover) { ctx.globalAlpha = 1; ctx.strokeStyle = text; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(px(g), py(g), r + 3, 0, 6.2832); ctx.stroke(); }
    }
    ctx.font = (W < 600 ? 11 : 13) + 'px system-ui, sans-serif'; ctx.textAlign = 'center'; labelBoxes = [];
    order.forEach((t) => {
      const xs = [], ys = [], ws = [];
      for (let g = 0; g < E; g++) if (team[g] === t && shownA[g] > 0.05) { xs.push(px(g)); ys.push(py(g)); ws.push(shownR[g] * shownR[g]); }
      if (!ws.length) return;
      const label = teamNames[t], wide = ctx.measureText(label).width + 8;
      const x = Math.max(wide / 2, Math.min(W - wide / 2, median(xs, ws))), mid = median(ys, ws);
      const free = function (y) { return !labelBoxes.some((b) => { return Math.abs(b[0] - x) < (b[2] + wide) / 2 && Math.abs(b[1] - y) < 17; }); };
      const y = [0, 17, -17, 34, -34].map((d) => { return mid + d; }).find(free);
      if (y === undefined) return;                 // no room beside its own cloud; pointing at a dot names it
      labelBoxes.push([x, y, wide]);
      ctx.globalAlpha = 0.82; ctx.fillStyle = bg; ctx.fillRect(x - wide / 2, y - 11, wide, 16);
      ctx.globalAlpha = 1; ctx.fillStyle = text; ctx.fillText(label, x, y + 1);
    });
    ctx.globalAlpha = 1;
    return moving;
  }

  // charts
  const days = D.days.map(() => { return { agents: D.kinds.map(() => { return 0; }), use: {}, open: 0, started: 0, msgs: 0, groups: 0, largest: 0, fresh: 0, tokens: 0 }; });
  D.kind_days.forEach((row, d) => { row.forEach((n, k) => { days[d].agents[k] += n; }); });
  for (let d0 = 0; d0 < N; d0++) addEv[d0].forEach((e) => { days[d0].started += e[1]; });
  D.links.forEach((l) => { days[l[0]].msgs += l[3]; });
  const sources = {};
  D.usage.forEach((u) => { days[u[0]].use[u[1]] = u[2]; days[u[0]].tokens += u[2]; sources[u[1]] = (sources[u[1]] || 0) + u[2]; });
  const providers = Object.keys(sources).sort((a, b) => { return (b === 'Claude') - (a === 'Claude') || sources[b] - sources[a]; });
  days.forEach((day, d) => {
    for (let g = 0; g < E; g++) {
      if (act[d][g]) { day.groups++; day.open += act[d][g]; day.largest = Math.max(day.largest, act[d][g]); }
      if (born[g] === d) day.fresh++;
    }
  });
  let heads = [];
  // a share too small to see is drawn at this height (of 100) and the rest of the bar makes room
  const SLIVER = 4;
  function heights(vals, max, share) {
    const sum = vals.reduce((s, v) => { return s + v; }, 0);
    if (!share) return vals.map((v) => { return v / max * 100; });
    const h = vals.map((v) => { return v / (sum || 1) * 100; });
    const thin = h.filter((x) => { return x && x < SLIVER; }).length, wide = h.reduce((s, x) => { return s + (x >= SLIVER ? x : 0); }, 0);
    return h.map((x) => { return !x ? 0 : x < SLIVER ? SLIVER : x * (100 - SLIVER * thin) / (wide || 1); });
  }
  function chart(id, names, value, hue, share) {
    const max = Math.max.apply(null, days.map((day) => { let s = 0; names.forEach((_n, i) => { s += value(day, i); }); return s; })) || 1;
    let out = '<svg viewBox="0 0 ' + N + ' 100" preserveAspectRatio="none" role="img" aria-label="' + names.join(', ') + ' by day">';
    days.forEach((day, d) => {
      let y = 100, vals = names.map((_n, i) => { return value(day, i); });
      const sum = vals.reduce((s, v) => { return s + v; }, 0);
      heights(vals, max, share).forEach((h, i) => {
        if (!h) return;
        y -= h; out += '<rect x="' + (d + 0.08) + '" y="' + y + '" width="0.84" height="' + h + '" style="fill:' + hue(i) + '"><title>' + D.days[d] + ': ' + names[i] + ' ' + big(vals[i]) + (share ? ', ' + pct(vals[i], sum) : '') + '</title></rect>';
      });
    });
    out += '<rect class="head" y="0" width="1" height="100" fill="currentColor" opacity="0.22"></rect></svg>';
    const el = $(id);
    el.innerHTML = out;
    el.parentNode.querySelector('small').textContent = share ? 'small shares drawn taller' : 'tallest day ' + big(max);
    $('keys').insertAdjacentHTML('beforeend', '<h3>' + el.parentNode.querySelector('h2').firstChild.textContent.trim() + '</h3><ul>' +
      names.map((n, i) => { return '<li><i style="background:' + hue(i) + '"></i>' + n + '</li>'; }).join('') + '</ul>');
    heads.push(el.querySelector('.head'));
    el.querySelector('svg').addEventListener('click', (ev) => {
      const b = ev.currentTarget.getBoundingClientRect();
      seek(Math.max(0, Math.min(N - 1, Math.floor((ev.clientX - b.left) / b.width * N))));
    });
  }
  const pct = function (part, sum) { const p = 100 * part / (sum || 1); return p && p < 0.1 ? 'under 0.1%' : p < 99.95 && p >= 99.5 ? p.toFixed(1) + '%' : p < 10 ? p.toFixed(1) + '%' : Math.round(p) + '%'; };
  // agent kinds: faint hues, alternating dark and pale, so none reads as a team colour
  const hueAt = function (i) { return css('--replay-kind-' + (i % 11)); };
  const providerHue = function (i) { return 'var(--p-' + providers[i].toLowerCase().replace(/ /g, '-') + ')'; };
  function charts() {
    heads = [];
    $('keys').innerHTML = '';
    const use = function (day, i) { return day.use[providers[i]] || 0; };
    chart('c-agents', D.kinds, (day, i) => { return day.agents[i]; }, hueAt);
    chart('c-tokens', providers, use, providerHue);
    chart('c-share', providers, use, providerHue, true);
    $('legend').innerHTML = order.map((t) => {
      return '<li><button type="button" data-t="' + t + '" aria-pressed="' + (focus === t) + '"><i style="' + markCss(t) + '"></i>' + teamNames[t] + '</button></li>';
    }).join('') + '<li><i style="background:' + colour(-1) + '"></i>No team</li>';
  }

  function weeks() {
    let rows = [], w = null;
    days.forEach((day, d) => {
      const monday = new Date(D.days[d] + 'T12:00:00Z').getUTCDay() === 1;
      if (!w || monday) rows.push(w = { from: D.days[d], n: 0, started: 0, msgs: 0, fresh: 0, largest: 0, tokens: 0, claude: 0, used: {} });
      w.n++; w.started += day.started; w.msgs += day.msgs; w.fresh += day.fresh; w.largest = Math.max(w.largest, day.largest);
      w.tokens += day.tokens; w.claude += day.use.Claude || 0;
      providers.forEach((p) => { if (day.use[p]) w.used[p] = 1; });
    });
    $('weeks').innerHTML = '<tr><th>Week from</th><th>Agents started</th><th>New groups</th><th>Agents per new group</th><th>Largest group open</th><th>Messages between groups</th><th>Tokens</th><th>Claude share</th><th>Providers</th></tr>' +
      rows.map((r) => {
        return '<tr><td>' + short(r.from) + (r.n < 7 ? ' (' + r.n + ' days)' : '') + '</td><td>' + fmt(r.started) + '</td><td>' + fmt(r.fresh) + '</td><td>' +
          (r.fresh ? (r.started / r.fresh).toFixed(1) : '–') + '</td><td>' + fmt(r.largest) + '</td><td>' + fmt(r.msgs) + '</td><td>' + big(r.tokens) + '</td><td>' +
          (r.tokens ? Math.round(100 * r.claude / r.tokens) + '%' : '–') + '</td><td>' + Object.keys(r.used).length + '</td></tr>';
      }).join('');
    const day = function (d) { return new Date(d + 'T12:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }); };
    const to = day(D.study.to) + (D.study.partial ? ' (part of that day)' : '');
    $('source').textContent = 'Tokens: token usage study, daily.csv, as of ' + to + '. Agents: counted ' + day(D.as_of.slice(0, 10)) + '.';
    $('note').textContent = 'Agents that started before 28 Sep are left out. Agents and messages are counted from records kept on one machine; early weeks have thinner records. Days are UTC. An agent is open from its first record to its last. Token figures are the daily figures of the token usage study (chimericlabs.xyz/research/token-usage), including cached input. Where the study has no measure for a provider on a day, that provider shows no tokens. In the share chart, a share under 4% is drawn 4% tall so that it can be seen; the figure on the bar is the true one.';
  }

  function stats() {
    let list;
    if (at >= N) {
      const msgs = days.reduce((s, x) => { return s + x.msgs; }, 0), tok = days.reduce((s, x) => { return s + x.tokens; }, 0);
      list = [[fmt(total), 'agents'], [fmt(E), 'groups'], [fmt(msgs), 'messages between groups'], [big(tok), 'tokens']];
    } else {
      const x = days[at];
      list = [[fmt(x.started), 'agents started'], [fmt(x.groups), 'groups at work'], [fmt(x.msgs), 'messages between groups'], [big(x.tokens), 'tokens'], [fmt(cum[at].reduce((s, n) => { return s + n; }, 0)), 'agents so far']];
    }
    $('stats').innerHTML = list.map((s) => { return '<li><b>' + s[0] + '</b>' + s[1] + '</li>'; }).join('');
  }

  let frame = 0, stepAt = 0, seen = true;
  function tick(now) {
    frame = 0;
    if (!seen) { stepAt = now; return; }  // off screen: hold until it is seen again
    if (playing && now - stepAt >= (fast ? 150 : 430)) {
      if (at >= N - 1) { stop(); seek(N); } else { stepAt = now; seek(at + 1, true); }
    }
    if (draw(now) || playing) wake();
  }
  function wake() { if (!frame) frame = requestAnimationFrame(tick); }
  function seek(d, keep) {
    at = d; since = performance.now(); if (!keep) stop();
    $('day').value = d; $('all').setAttribute('aria-pressed', d >= N);
    $('when').textContent = d >= N ? short(D.days[0]) + ' to ' + short(D.days[N - 1]) : new Date(D.days[d] + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' });
    heads.forEach((h) => { h.setAttribute('x', d >= N ? -2 : d); });
    stats(); wake();
  }
  function stop() { playing = false; $('play').textContent = 'Play'; }
  $('day').max = N;
  $('day').addEventListener('input', function () { seek(+this.value); });
  $('play').addEventListener('click', function () {
    if (playing) return stop();
    if (at >= N) { shownR.fill(0); shownA.fill(0); seek(0); }
    playing = true; stepAt = performance.now(); document.querySelector('.rp-screen').scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth' }); this.textContent = 'Pause'; wake();
  });
  $('fast').addEventListener('click', function () { fast = !fast; this.setAttribute('aria-pressed', fast); });
  $('all').addEventListener('click', () => { seek(N); });
  $('legend').addEventListener('click', (ev) => {
    const b = ev.target.closest('button'); if (!b) return;
    focus = focus === +b.dataset.t ? -1 : +b.dataset.t;
    Array.from($('legend').querySelectorAll('button')).forEach((x) => { x.setAttribute('aria-pressed', focus === +x.dataset.t); });
    wake();
  });
  function point(ev) {
    let b = canvas.getBoundingClientRect(), x = ev.clientX - b.left, y = ev.clientY - b.top, best = -1, near = Infinity;
    for (let g = 0; g < E; g++) {
      if (shownA[g] < 0.05) continue;
      const off = Math.hypot(px(g) - x, py(g) - y), r = shownR[g] * view.k, inside = off <= r;
      // under the cursor the smallest dot wins; else the nearest edge within 8px
      const score = inside ? r - 1e6 : off - r;
      if ((inside || off - r < 8) && score < near) { near = score; best = g; }
    }
    hover = best; const tip = $('tip'); tip.hidden = best < 0;
    if (best >= 0) {
      const t = team[best];
      tip.textContent = (t < 0 ? 'No team' : teamNames[t]) + ': group of ' + fmt(size[best]) + ', ' + short(D.days[born[best]]) + (last[best] > born[best] ? ' to ' + short(D.days[last[best]]) : '') + (neigh.has(best) ? ', messages with ' + neigh.get(best).size : '');
      tip.style.left = Math.max(0, Math.min(x + 12, W - 240)) + 'px'; tip.style.top = (y + 12) + 'px';
    }
    wake();
  }
  canvas.addEventListener('pointermove', point); canvas.addEventListener('pointerdown', point);
  canvas.addEventListener('pointerleave', () => { hover = -1; $('tip').hidden = true; wake(); });
  if (window.ResizeObserver) new ResizeObserver(() => { fit(); wake(); }).observe(canvas.parentNode);
  else addEventListener('resize', () => { fit(); wake(); });
  if (window.IntersectionObserver) new IntersectionObserver((e) => { seen = e[0].isIntersecting; if (seen) wake(); }).observe(document.querySelector('.rp-screen'));
  light.addEventListener('change', () => { charts(); seek(at, true); });

  charts(); weeks(); fit();
  for (let g = 0; g < E; g++) { const t0 = target(g); shownR[g] = t0[0]; shownA[g] = t0[1]; }
  const q = /[?&]day=(\d+)/.exec(location.search);
  seek(q ? Math.min(N, +q[1]) : N);
  if (q) for (let g = 0; g < E; g++) { const t1 = target(g); shownR[g] = t1[0]; shownA[g] = t1[1]; }
  draw(performance.now());
  if (/[?&]play\b/.test(location.search)) $('play').click();
}
initReplay();
