// The replay's teams, shared with the mycelium view: the research projects are one cluster, as on the map,
// and hues go to the teams with the most agents first.
function replayTeams(D) {
  'use strict';
  const research = D.teams.map((name) => { return /^Research (project [A-Z]|projects|branch integration)$/.test(name); }), one = research.indexOf(true);
  const names = D.teams.map((name, t) => { return t === one ? 'Research' : name; });
  const of = [], agents = D.teams.map(() => { return 0; });
  D.groups.forEach((g) => {
    const t = research[g.t] ? one : g.t;
    for (let i = 0; i < (g.c || 1); i++) { of.push(t); if (t >= 0) agents[t] += g.n; }
  });
  // a record with c stands for c groups alike; they come last, so the links' indices hold
  const order = agents.map((_n, i) => { return i; }).filter((i) => { return agents[i]; }).sort((a, b) => { return agents[b] - agents[a]; });
  // ten token hues, each used twice: the second of a pair gets a ring round its dot, so all 20 teams differ
  return { research: research, one: one, names: names, of: of, order: order, HUES: 10 };
}

// Builds the replay inside root: replay.html's main, with its own header, or a section of the article. With
// opts.compact it is the small plate beside the opening: the picture, Play and the day slider, playing by
// itself unless the reader asks for less motion. Same code, same data.
function mountReplay(root, opts) {
  'use strict';
  const compact = !!(opts && opts.compact), pre = compact ? 'rpc-' : 'rp-';
  const D = window.REPLAY, $ = function (id) { return document.getElementById(pre + id); };
  if (!D) { root.insertAdjacentHTML('beforeend', '<p class="rp-note">The data file did not load.</p>'); return; }
  let screen = root.querySelector('.rp-screen');
  if (compact) root.textContent = '';
  if (compact || !screen) { root.insertAdjacentHTML('afterbegin', '<div class="rp-screen"></div>'); screen = root.firstElementChild; }
  const part = function (title, body) { return '<section class="rp-part"><h3>' + title + '</h3>' + body + '</section>'; };
  const chartBox = function (title, id) { return '<section><h3>' + title + ' <small></small></h3><div class="rp-chart" id="rp-' + id + '"></div><p class="rp-axis"><span></span><span></span></p></section>'; };
  const show = compact ? '' : '<div class="rp-show"><span id="rp-show-label">Show</span><div class="seg" role="group" aria-labelledby="rp-show-label"><button id="rp-mode-agents" type="button" aria-pressed="true">Agents</button><button id="rp-mode-commits" type="button" aria-pressed="false">Commits</button></div></div>';
  const bar = show + '<div class="rp-bar">' +
    '<button class="fl-btn" id="' + pre + 'play" type="button">Play</button>' +
    '<input id="' + pre + 'day" type="range" min="0" step="1" aria-label="Day"><output id="' + pre + 'when" for="' + pre + 'day"' + (compact ? ' aria-live="off"' : '') + '></output>' +
    (compact ? '' : '<button class="fl-btn" id="rp-fast" type="button" aria-pressed="false">Faster</button><button class="fl-btn" id="rp-all" type="button">Whole period</button>') + '</div>';
  const stage = '<div class="rp-stage"><canvas id="' + pre + 'swarm" tabindex="0" role="img" aria-label="Dots for groups of agents, clustered by team, joined by message lines"></canvas><div class="rp-tip" id="' + pre + 'tip" hidden></div></div>';
  screen.insertAdjacentHTML('beforeend', compact ? stage + bar : bar + stage +
    '<p class="rp-scope small"><strong>All teams.</strong> The charts and totals below do not change when a team is picked.</p><div class="rp-charts">' + chartBox('Runs and jobs started', 'c-agents') + chartBox('Tokens by provider', 'c-tokens') + chartBox('Provider share', 'c-share') + '</div>' +
    '<ul class="rp-stats" id="rp-stats"></ul><p class="rp-source small" id="rp-source"></p>');
  if (!compact) root.insertAdjacentHTML('beforeend',
    part('Team key', '<ul class="rp-legend" id="rp-legend"></ul>') +
    part('Chart keys', '<div class="rp-keys" id="rp-keys"></div>') +
    '<details class="rp-part rp-more" open><summary>Week by week, all teams</summary><div class="rp-scroll scroll"><table class="rp-weeks" id="rp-weeks"></table></div></details>' +
    part('Notes', '<p class="rp-note small rp-about" id="rp-note"></p>'));
  // a record with c stands for c groups alike; they follow the others, so the links' indices hold
  const groups = [];
  D.groups.forEach((g) => { for (let i = 0; i < (g.c || 1); i++) groups.push(g); });
  const N = D.days.length, E = groups.length;
  const fmt = function (n) { return Math.round(n).toLocaleString('en-US'); };
  const big = function (n) { return n >= 1e9 ? (n / 1e9).toFixed(1) + ' B' : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e8 ? 0 : 1) + ' M' : fmt(n); };
  const short = window.DAY.day;
  // the switch: agents is the default; commits, its own file, is read only once it is asked for
  let mode = 'agents', C = null, commitsFile = null, commitDots = [], cDayTotals = [], cTotals = {}, cNames = [], hasBranches = false;
  let cOrder = [], cBounds = null, cRepos = [], shownCA = new Float32Array(0);
  const commitDot = 10;

  // per group: agents so far and agents open, by day; read from the per-group, per-day counts
  const T = replayTeams(D), one = T.one, teamNames = T.names, team = T.of;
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
  // the plate's loop starts once a quarter of the fleet is there, so no frame of it looks empty
  const loopFrom = Math.max(0, cum.findIndex((row) => { return row.reduce((s, n) => { return s + n; }, 0) >= total / 4; }));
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
  const order = T.order, TEAM_HUES = T.HUES;
  const dark = matchMedia('(prefers-color-scheme: dark)');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  function colour(t) {
    const i = order.indexOf(t);
    if (i < 0) return css('--ink-2');
    return css('--replay-team-' + (i % TEAM_HUES));
  }
  const ringed = function (t) { return order.indexOf(t) >= TEAM_HUES; };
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
  // the places are worked out once, for both mounts
  const kept = window.RP_LAYOUT;
  if (kept && kept.of === D) { X.set(kept.x); Y.set(kept.y); for (let g = 0; g < E; g++) rad[g] = R(size[g]); }
  else { layout(); window.RP_LAYOUT = { of: D, x: X, y: Y }; }

  // drawing
  let canvas = $('swarm'), ctx = canvas.getContext('2d'), W = 0, H = 0, view = { k: 1, x: 0, y: 0 };
  let at = N, playing = false, fast = false, focus = -1, hover = -1, since = 0;
  const shownR = new Float32Array(E), shownA = new Float32Array(E);
  const css = function (v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); };
  function fit() {
    const box = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (!box.width) return;                    // its section is shut: the observer calls again when it opens
    W = box.width; H = box.height; canvas.width = W * dpr; canvas.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    if (mode === 'commits' && cBounds) { x0 = cBounds.x0; x1 = cBounds.x1; y0 = cBounds.y0; y1 = cBounds.y1; }
    else for (let g = 0; g < E; g++) { x0 = Math.min(x0, X[g] - rad[g]); x1 = Math.max(x1, X[g] + rad[g]); y0 = Math.min(y0, Y[g] - rad[g]); y1 = Math.max(y1, Y[g] + rad[g]); }
    if (compact) {
      view.k = Math.min((W - 8) / (x1 - x0), (H - 8) / (y1 - y0));
      view.x = W / 2 - view.k * (x0 + x1) / 2; view.y = H / 2 - view.k * (y0 + y1) / 2;
      return;
    }
    const pad = 12, padB = 28;
    view.k = Math.min((W - 2 * pad) / (x1 - x0), (H - pad - padB) / (y1 - y0));
    view.x = pad + (W - 2 * pad) / 2 - view.k * (x0 + x1) / 2;
    view.y = pad + (H - pad - padB) / 2 - view.k * (y0 + y1) / 2;
  }
  const px = function (g) { return view.x + view.k * X[g]; }, py = function (g) { return view.y + view.k * Y[g]; };
  function target(g) {
    const whole = at >= N, n = whole ? size[g] : cum[at][g];
    const open = whole ? n : act[at][g];
    let a = !n ? 0 : open ? 0.95 : dark.matches ? 0.18 : 0.28;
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
  function markCss(t) { const c = colour(t); return 'background:' + c + (ringed(t) ? ';box-shadow:0 0 0 2px ' + css('--surface') + ',0 0 0 3.5px ' + c : ''); }
  function draw(now) {
    if (!W) return false;
    if (mode === 'commits') return drawCommits(now);
    let whole = at >= N, moving = false, text = css('--ink');
    const lit = new Set();                         // teams with a dot on show
    const fill = colour;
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
      if (shownA[g] > 0.05) lit.add(team[g]);
      ctx.globalAlpha = shownA[g]; ctx.fillStyle = fill(team[g]);
      ctx.beginPath(); ctx.arc(px(g), py(g), Math.max(0.8, r), 0, 6.2832); ctx.fill();
      if (ringed(team[g]) && r > 0.2) { ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(px(g), py(g), r + 2.5, 0, 6.2832); ctx.stroke(); }
      if (!whole && born[g] === at && age < 1) {
        ctx.globalAlpha = 1 - age; ctx.strokeStyle = fill(team[g]); ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(px(g), py(g), r + 2 + age * 12, 0, 6.2832); ctx.stroke(); moving = true;
      }
      if (g === hover) { ctx.globalAlpha = 1; ctx.strokeStyle = text; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(px(g), py(g), r + 3, 0, 6.2832); ctx.stroke(); }
    }
    // a narrow canvas has room to name only the six teams with the most on show
    const shownOf = function (t) { let n = 0; for (let g = 0; g < E; g++) if (team[g] === t && shownA[g] > 0.05) n += size[g]; return n; };
    const named = W < 520 ? order.map((t) => { return [t, shownOf(t)]; }).sort((a, b) => { return b[1] - a[1]; }).slice(0, 6).map((x) => { return x[0]; }) : order;
    if (!compact) nameTeams(named, (t) => {
      const list = [];
      for (let g = 0; g < E; g++) if (team[g] === t) list.push([px(g), py(g)]);
      return list;
    }, (t) => { return teamNames[t]; }, lit);
    ctx.globalAlpha = 1;
    return moving;
  }

  // A team's cloud: the middle of its dots and the reach of nine in ten, so a few strays do not move its name.
  function cloudOf(dots) {
    const mid = function (list, share) { return list.sort((a, b) => { return a - b; })[Math.min(list.length - 1, Math.floor(list.length * share))]; };
    const x = mid(dots.map((d) => { return d[0]; }), 0.5), y = mid(dots.map((d) => { return d[1]; }), 0.5);
    return { x: x, y: y, r: mid(dots.map((d) => { return Math.hypot(d[0] - x, d[1] - y); }), 0.9) + 3 };
  }
  // Names keep one place while the days play: under or over the team's own cloud, or on it where neighbours leave no room.
  let namePlan = null;
  function planNames(list, gather, labelOf) {
    const clouds = new Map(), taken = [], spots = new Map();
    (mode === 'commits' ? cOrder : order).forEach((t) => { const dots = gather(t); if (dots.length) clouds.set(t, cloudOf(dots)); });
    list.forEach((t) => {
      const c = clouds.get(t);
      if (!c) return;
      const wide = ctx.measureText(labelOf(t)).width + 8;
      let best = 1e9, spot = null;
      [[c.r + 13, 0], [-c.r - 7, 1], [4, 9], [c.r * 0.5, 10], [-c.r * 0.5, 10]].forEach((row) => {
        [0, -0.3, 0.3, -0.6, 0.6].forEach((shift) => {
          const x = Math.max(wide / 2, Math.min(W - wide / 2, c.x + shift * c.r)), y = c.y + row[0];
          const box = [x - wide / 2, x + wide / 2, y - 11, y + 5];
          if (box[2] < 0 || box[3] > H || taken.some((b) => { return box[0] < b[1] && b[0] < box[1] && box[2] < b[3] && b[2] < box[3]; })) return;
          let cost = row[1] + Math.abs(x - c.x) / 12;
          clouds.forEach((o, u) => {
            if (u === t) return;
            const gap = Math.hypot(o.x - Math.max(box[0], Math.min(o.x, box[1])), o.y - Math.max(box[2], Math.min(o.y, box[3])));
            cost += 2 * Math.max(0, o.r - gap);
          });
          if (cost < best) { best = cost; spot = [x, y, wide]; }
        });
      });
      if (!spot) return;                           // no room; pointing at a dot names it
      taken.push([spot[0] - spot[2] / 2, spot[0] + spot[2] / 2, spot[1] - 11, spot[1] + 5]);
      spots.set(t, spot);
    });
    return spots;
  }
  function nameTeams(list, gather, labelOf, lit) {
    const text = css('--ink'), bg = css('--surface');
    ctx.font = '12px ' + css('--f-body'); ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
    const key = [mode, W, H, view.x, view.y, view.k, ctx.font, document.fonts ? document.fonts.status : '', list.join()].join('|');
    if (!namePlan || namePlan.key !== key) namePlan = { key: key, spots: planNames(list, gather, labelOf) };
    labelBoxes = [];
    list.forEach((t) => {
      const spot = namePlan.spots.get(t);
      if (!spot || !lit.has(t)) return;
      labelBoxes.push([spot[0] - spot[2] / 2, spot[0] + spot[2] / 2, spot[1] - 11, spot[1] + 5]);
      ctx.globalAlpha = 0.9; ctx.fillStyle = bg; ctx.fillRect(spot[0] - spot[2] / 2, spot[1] - 11, spot[2], 16);
      ctx.globalAlpha = 1; ctx.fillStyle = text; ctx.fillText(labelOf(t), spot[0], spot[1] + 1);
    });
  }

  // commits: one small dot per N commits, packed in a sunflower spiral for its team in the team's colour
  function setupCommits() {
    const idx = {}; D.days.forEach((name, i) => { idx[name] = i; });
    hasBranches = C.repos.every((repo) => { return repo.days.every((row) => { return Number.isInteger(row.other); }); });
    commitDots = [];
    const repos = [];
    C.repos.forEach((repo, ri) => {
      const day = Array.from({ length: N }, () => { return { commits: 0, merges: 0, files: 0, other: 0 }; });
      repo.days.forEach((row) => {
        const d = idx[C.days[row.day]];
        if (d === undefined) return;
        const x = day[d]; x.commits += row.commits; x.merges += row.merges; x.files += row.files; x.other += row.other || 0;
      });
      const cumulate = function (key) { let s = 0; return day.map((x) => { s += x[key]; return s; }); };
      const cum = cumulate('commits'), cumM = cumulate('merges'), cumF = cumulate('files');
      const total = cum[N - 1];
      if (!total && !day.some((x) => { return x.other; })) return;
      const team = repo.team >= 0 && T.research[repo.team] ? one : repo.team;
      const r = { idx: ri, label: repo.label, masked: repo.masked, team: team, day: day,
        total: total, merges: cumM[N - 1], files: cumF[N - 1], cum: cum, cumM: cumM, cumF: cumF, dots: [] };
      repos.push(r);
      const nDots = Math.ceil(total / commitDot);
      for (let k = 0; k < nDots; k++) {
        const upTo = Math.min(total, (k + 1) * commitDot);
        let born = 0; while (cum[born] <= k * commitDot && born < N) born++;   // the day its first commit landed
        const dot = { repo: r, team: team, born: Math.min(born, N - 1), weight: upTo - k * commitDot, k: k, x: 0, y: 0, r: R(commitDot) };
        commitDots.push(dot); r.dots.push(dot);
      }
    });
    // each team's cloud is big enough for its dots; the largest takes the middle, the rest ring round it
    const byTeam = new Map();
    commitDots.forEach((dot) => { let list = byTeam.get(dot.team); if (!list) byTeam.set(dot.team, list = []); list.push(dot); });
    cOrder = Array.from(byTeam.keys()).sort((a, b) => { return byTeam.get(b).length - byTeam.get(a).length; });
    const rd = R(commitDot), step = rd * 1.15, anchors = {}, placed = [], room = 10, stretch = Math.max(1, Math.min(1.9, W / H));
    cOrder.forEach((t) => {
      const n = byTeam.get(t).length, cr = step * Math.sqrt(Math.max(0, n - 0.5)) + rd;
      let at = null;
      for (let far = 0; !at; far += 8) {
        for (let k = 0; k < 48 && !at; k++) {
          const a = k * 2.399963, x = Math.cos(a) * far * stretch, y = Math.sin(a) * far;
          if (placed.every((c) => { return Math.hypot(c[0] - x, c[1] - y) >= c[2] + cr + room; })) { at = [x, y]; placed.push([x, y, cr + room]); }
        }
      }
      anchors[t] = at;
    });
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    cOrder.forEach((t) => {
      const at = anchors[t], list = byTeam.get(t);
      list.sort((a, b) => { return a.born - b.born || a.repo.idx - b.repo.idx || a.k - b.k; });
      list.forEach((dot, j) => {
        const r = step * Math.sqrt(j + 0.5), th = j * 2.399963;
        dot.x = at[0] + r * Math.cos(th); dot.y = at[1] + r * Math.sin(th);
        x0 = Math.min(x0, dot.x - rd); x1 = Math.max(x1, dot.x + rd); y0 = Math.min(y0, dot.y - rd); y1 = Math.max(y1, dot.y + rd);
      });
    });
    cBounds = commitDots.length ? { x0: x0, x1: x1, y0: y0, y1: y1 } : { x0: -1, x1: 1, y0: -1, y1: 1 };
    const sum = function (d, key) { return repos.reduce((s, r) => { return s + r.day[d][key]; }, 0); };
    cDayTotals = Array.from({ length: N }, (_x, d) => { return { commits: sum(d, 'commits'), merges: sum(d, 'merges'), files: sum(d, 'files'), other: sum(d, 'other') }; });
    cTotals = { commits: 0, merges: 0, files: 0, other: 0 };
    cDayTotals.forEach((x) => { Object.keys(x).forEach((k) => { cTotals[k] += x[k]; }); });
    days.forEach((day, d) => {
      day.ct = new Array(order.length + 1).fill(0);
      repos.forEach((r) => { const i = order.indexOf(r.team); day.ct[i >= 0 ? i : order.length] += r.day[d].commits; });
    });
    cNames = order.map((t) => { return teamNames[t]; }).concat(['Private projects']);
    cRepos = repos;
    shownCA = new Float32Array(commitDots.length);
  }

  function drawCommits(now) {
    const whole = at >= N, text = css('--ink'), lit = new Set();
    let moving = false;
    ctx.clearRect(0, 0, W, H);
    const age = since && !calm.matches ? Math.max(0, Math.min(1, (now - since) / 600)) : 1;
    const rpx = commitDots.length ? Math.max(0.8, R(commitDot) * view.k) : 1;
    for (let i = 0; i < commitDots.length; i++) {
      const dot = commitDots[i], on = whole || at >= dot.born;
      let a = on ? 0.95 : 0;
      if (on && focus >= 0 && dot.team !== focus) a *= 0.12;
      shownCA[i] += (a - shownCA[i]) * (calm.matches ? 1 : 0.25);
      if (Math.abs(a - shownCA[i]) > 0.01) moving = true;
      if (shownCA[i] < 0.02) continue;
      if (shownCA[i] > 0.05) lit.add(dot.team);
      const sx = view.x + view.k * dot.x, sy = view.y + view.k * dot.y;
      ctx.globalAlpha = shownCA[i]; ctx.fillStyle = colour(dot.team);
      ctx.beginPath(); ctx.arc(sx, sy, rpx, 0, 6.2832); ctx.fill();
      if (ringed(dot.team)) { ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(sx, sy, rpx + 2.5, 0, 6.2832); ctx.stroke(); }
      if (i === hover) { ctx.globalAlpha = 1; ctx.strokeStyle = text; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(sx, sy, rpx + 3, 0, 6.2832); ctx.stroke(); }
      if (!whole && dot.born === at && age < 1) {
        ctx.globalAlpha = 1 - age; ctx.strokeStyle = colour(dot.team); ctx.lineWidth = 1.1;
        ctx.beginPath(); ctx.arc(sx, sy, rpx + 2 + age * 8, 0, 6.2832); ctx.stroke(); moving = true;
      }
    }
    let list = cOrder;
    if (W < 520) {
      const w = {};
      commitDots.forEach((dot, i) => { if (shownCA[i] > 0.05) w[dot.team] = (w[dot.team] || 0) + dot.weight; });
      list = cOrder.map((t) => { return [t, w[t] || 0]; }).sort((a, b) => { return b[1] - a[1]; }).slice(0, 6).map((x) => { return x[0]; });
    }
    if (!compact) nameTeams(list, (t) => {
      const dots = [];
      commitDots.forEach((dot) => { if (dot.team === t) dots.push([view.x + view.k * dot.x, view.y + view.k * dot.y]); });
      return dots;
    }, teamLabel, lit);
    ctx.globalAlpha = 1;
    return moving;
  }

  // Commits loads its own data file the first time it is asked for; agents never waits on it
  function loadCommits() {
    if (window.COMMITS) return Promise.resolve();
    return commitsFile || (commitsFile = new Promise((done, fail) => {
      const s = document.createElement('script');
      s.src = 'data/commits.js';
      s.onload = () => { if (window.COMMITS) done(); else fail(); };
      s.onerror = () => { commitsFile = null; s.remove(); fail(); };
      document.body.appendChild(s);
    }));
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
  function heights(vals, max, share) {
    const sum = vals.reduce((s, v) => { return s + v; }, 0);
    return vals.map((v) => { return v / (share ? sum || 1 : max) * 100; });
  }
  function chart(id, names, value, hue, share) {
    const max = Math.max.apply(null, days.map((day) => { let s = 0; names.forEach((_n, i) => { s += value(day, i); }); return s; })) || 1;
    let out = '<svg viewBox="0 0 ' + N + ' 100" preserveAspectRatio="none" role="img" aria-label="' + names.join(', ') + ' by day">';
    days.forEach((day, d) => {
      let y = 100, vals = names.map((_n, i) => { return value(day, i); });
      const sum = vals.reduce((s, v) => { return s + v; }, 0);
      heights(vals, max, share).forEach((h, i) => {
        if (!h) return;
        y -= h; out += '<rect x="' + (d + 0.08) + '" y="' + y + '" width="0.84" height="' + h + '" style="fill:' + hue(i) + '"><title>' + short(D.days[d]) + ': ' + names[i] + ' ' + big(vals[i]) + (share ? ', ' + pct(vals[i], sum) : '') + '</title></rect>';
      });
    });
    out += '<rect class="head" y="0" width="1" height="100" fill="currentColor" opacity="0.22"></rect></svg>';
    const el = $(id);
    el.innerHTML = out;
    el.parentNode.querySelector('small').textContent = share ? 'of each day' : 'tallest day ' + big(max);
    el.nextElementSibling.firstChild.textContent = short(D.days[0]);
    el.nextElementSibling.lastChild.textContent = short(D.days[N - 1]);
    $('keys').insertAdjacentHTML('beforeend', '<h4>' + el.parentNode.querySelector('h3').firstChild.textContent.trim() + '</h4><ul>' +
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
    const commits = mode === 'commits', use = function (day, i) { return day.use[providers[i]] || 0; };
    $('c-agents').parentNode.querySelector('h3').firstChild.textContent = commits ? (hasBranches ? 'Commits landed ' : 'Commits across all refs ') : 'Runs and jobs started ';
    if (commits) chart('c-agents', cNames, (day, i) => { return day.ct[i]; }, (i) => { return colour(i < order.length ? order[i] : -1); });
    else chart('c-agents', D.kinds, (day, i) => { return day.agents[i]; }, hueAt);
    $('c-tokens').parentNode.hidden = commits;
    $('c-share').parentNode.hidden = commits;
    if (!commits) {
      chart('c-tokens', providers, use, providerHue);
      chart('c-share', providers, use, providerHue, true);
    }
    $('legend').innerHTML = order.map((t) => {
      return '<li><button type="button" data-t="' + t + '" aria-pressed="' + (focus === t) + '"><i style="' + markCss(t) + '"></i>' + teamNames[t] + '</button></li>';
    }).join('') + '<li><i style="background:' + colour(-1) + '"></i>' + (commits ? 'Private projects' : 'No team') + '</li>';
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
    const heads2 = ['Week from', 'Runs and jobs started', 'New groups', 'Runs and jobs per new group', 'Largest group open', 'Messages between groups', 'Tokens', 'Claude share', 'Providers'];
    $('weeks').innerHTML = '<tr>' + heads2.map((h) => { return '<th>' + h + '</th>'; }).join('') + '</tr>' +
      rows.map((r) => {
        const cells = [short(r.from) + (r.n < 7 ? ' (' + r.n + ' days)' : ''), fmt(r.started), fmt(r.fresh), r.fresh ? (r.started / r.fresh).toFixed(1) : '–', fmt(r.largest), fmt(r.msgs), big(r.tokens),
          r.tokens ? Math.round(100 * r.claude / r.tokens) + '%' : '–', Object.keys(r.used).length];
        return '<tr>' + cells.map((c, i) => { return '<td data-label="' + heads2[i] + '">' + c + '</td>'; }).join('') + '</tr>';
      }).join('');
    captions();
  }

  function captions() {
    const day = function (d) { return window.DAY.day(d, true); };
    if (mode === 'commits') {
      $('source').textContent = (hasBranches ? 'Landed on the default branch, or unique to other branches, by commit date. ' : 'Partial snapshot across all refs; no branch breakdown. ') +
        'Commits are attributed to the team that works most in their repository on the map. Local Git history as of ' + day(C.as_of.slice(0, 10)) + '.';
      $('note').textContent = 'Each dot is up to ' + commitDot + ' commits. A commit is not an agent, and more commits are not better results. A file counts once for each day it changed. Masked repositories appear only as totals. Days are UTC.';
      return;
    }
    const to = day(D.study.to) + (D.study.partial ? ' (part of that day)' : '');
    $('source').textContent = 'Tokens: token usage study, daily.csv, as of ' + to + '. Runs and jobs: counted ' + day(D.as_of.slice(0, 10)) + '.';
    $('note').textContent = 'Runs and jobs that started before 28 Sep are left out. Runs, jobs and messages are counted from records kept on one machine; early weeks have thinner records. Days are UTC. A group is open from its first record to its last. Token figures are the daily figures of the token usage study (chimericlabs.xyz/research/token-usage), including cached input. Where the study has no measure for a provider on a day, that provider shows no tokens.';
  }

  function stats() {
    let list;
    if (mode === 'commits') {
      const whole = at >= N, x = whole ? cTotals : cDayTotals[at], lands = hasBranches ? 'landed' : 'commits';
      list = [[fmt(x.commits), whole ? lands : lands + ' that day']];
      if (hasBranches) list.push([fmt(x.other), 'other branches']);
      list.push([fmt(x.merges), 'merges'], [fmt(x.files), 'file changes']);
      if (!whole) list.push([fmt(cRepos.reduce((s, r) => { return s + r.cum[at]; }, 0)), 'commits so far']);
    } else if (at >= N) {
      const msgs = days.reduce((s, x) => { return s + x.msgs; }, 0), tok = days.reduce((s, x) => { return s + x.tokens; }, 0);
      list = [[fmt(total), 'runs and jobs'], [fmt(E), 'groups'], [fmt(msgs), 'messages between groups'], [big(tok), 'tokens']];
    } else {
      const x = days[at];
      list = [[fmt(x.started), 'runs and jobs started'], [fmt(x.groups), 'groups at work'], [fmt(x.msgs), 'messages between groups'], [big(x.tokens), 'tokens'], [fmt(cum[at].reduce((s, n) => { return s + n; }, 0)), 'runs and jobs so far']];
    }
    canvas.setAttribute('aria-label', (mode === 'commits' ? 'Dots for commits by team and repository. ' : 'Dots for groups of agents by team, joined by message lines. ') + $('when').textContent + ': ' + list.map((s) => { return s[0] + ' ' + s[1]; }).join(', ') + '. Arrow keys change the day.');
    $('stats').innerHTML = '<li><b>All teams</b></li>' + list.map((s) => { return '<li><b>' + s[0] + '</b>' + s[1] + '</li>'; }).join('');
  }

  let frame = 0, stepAt = 0, seen = true, drawn = false;
  function tick(now) {
    frame = 0;
    if (!seen && drawn) { stepAt = now; return; }  // off screen: hold, but never leave the canvas blank
    drawn = true;
    // the small plate rests on the last day, then starts over
    if (playing && now - stepAt >= (compact && at >= N - 1 ? 2500 : fast ? 150 : 430)) {
      if (at >= N - 1 && !compact) { stop(); seek(N); } else { stepAt = now; seek(at >= N - 1 ? loopFrom : at + 1, true); }
    }
    if (draw(now) || playing) wake();
  }
  function wake() { if (!frame) frame = requestAnimationFrame(tick); }
  function seek(d, keep) {
    at = d; since = performance.now(); if (!keep) stop();
    $('day').value = d; if (!compact) $('all').setAttribute('aria-pressed', d >= N);
    $('when').textContent = d >= N ? short(D.days[0]) + ' to ' + short(D.days[N - 1]) : short(D.days[d]);
    $('day').setAttribute('aria-valuetext', $('when').textContent);
    heads.forEach((h) => { h.setAttribute('x', d >= N ? -2 : d); });
    if (!compact) stats();
    if (hover >= 0 && mode === 'commits') {
      if (commitDots[hover].born > at) { hover = -1; $('tip').hidden = true; } else $('tip').textContent = commitTip(commitDots[hover]);
    }
    wake();
  }
  function stop() { playing = false; $('play').textContent = 'Play'; }
  $('day').max = N;
  $('day').addEventListener('input', function () { seek(+this.value); });
  canvas.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!step) return;
    e.preventDefault(); seek(Math.max(0, Math.min(N, at + step)));
  });
  function play() { playing = true; stepAt = performance.now(); $('play').textContent = 'Pause'; wake(); }
  $('play').addEventListener('click', () => {
    if (playing) return stop();
    if (at >= N) { shownR.fill(0); shownA.fill(0); shownCA.fill(0); seek(0); }
    play();
  });
  if (!compact) $('fast').addEventListener('click', function () { fast = !fast; this.setAttribute('aria-pressed', fast); });
  if (!compact) $('all').addEventListener('click', () => { seek(N); });
  function setMode(m) {
    mode = m; hover = -1; $('tip').hidden = true;
    $('mode-agents').setAttribute('aria-pressed', m === 'agents');
    $('mode-commits').setAttribute('aria-pressed', m === 'commits');
    $('weeks').closest('details').hidden = m === 'commits';
    const chartGrid = root.querySelector('.rp-charts');
    if (chartGrid) chartGrid.classList.toggle('rp-charts--one', m === 'commits');
    const lead = document.getElementById('rp-intro-lead'), sub = document.getElementById('rp-intro-sub');
    if (lead && sub) {
      const from = window.DAY.day(D.days[0]);
      if (m === 'commits') {
        lead.textContent = 'Press play and watch commits appear, day by day from ' + from + '.';
        sub.textContent = 'Each dot is up to ' + commitDot + ' commits. Colour shows the team they are attributed to.';
      } else {
        lead.textContent = 'Press play and watch teams appear and message one another, day by day from ' + from + '.';
        sub.textContent = 'Each dot is one group: a lead session or job and every agent it started. Lines are messages between groups. Pick a team to highlight its groups and connections.';
      }
    }
    fit(); charts(); captions(); seek(at, true); wake();
  }
  let wanted = 'agents';                           // the last button pressed, while the commits file loads
  if (!compact) $('mode-agents').addEventListener('click', () => { wanted = 'agents'; setMode('agents'); });
  if (!compact) $('mode-commits').addEventListener('click', () => {
    wanted = 'commits';
    loadCommits().then(() => { if (wanted !== 'commits') return; if (!C) { C = window.COMMITS; setupCommits(); } setMode('commits'); },
      () => { if (wanted === 'commits') $('source').textContent = 'The commits data did not load.'; });
  });
  if (!compact) $('legend').addEventListener('click', (ev) => {
    const b = ev.target.closest('button'); if (!b) return;
    focus = focus === +b.dataset.t ? -1 : +b.dataset.t;
    Array.from($('legend').querySelectorAll('button')).forEach((x) => { x.setAttribute('aria-pressed', focus === +x.dataset.t); });
    wake();
  });
  // the dot under the pointer, else the nearest edge within 8px; pos(i) gives its centre and radius
  function nearest(n, x, y, shown, pos) {
    let best = -1, near = Infinity;
    for (let i = 0; i < n; i++) {
      if (shown(i) < 0.05) continue;
      const p = pos(i), off = Math.hypot(p[0] - x, p[1] - y), inside = off <= p[2];
      // under the cursor the smallest dot wins
      const score = inside ? p[2] - 1e6 : off - p[2];
      if ((inside || off - p[2] < 8) && score < near) { near = score; best = i; }
    }
    return best;
  }
  function groupTip(g) {
    const t = team[g];
    return (t < 0 ? 'No team' : teamNames[t]) + ': group of ' + fmt(size[g]) + ', ' + short(D.days[born[g]]) + (last[g] > born[g] ? ' to ' + short(D.days[last[g]]) : '') + (neigh.has(g) ? ', messages with ' + neigh.get(g).size : '');
  }
  function teamLabel(t) { return t < 0 ? 'Private projects' : teamNames[t]; }
  function commitTip(dot) {
    const whole = at >= N, r = dot.repo, n = whole ? dot.weight : Math.min(dot.weight, r.cum[at] - dot.k * commitDot);
    return 'Commits attributed to ' + teamLabel(dot.team) + ' in ' + (r.masked ? 'masked repositories' : r.label) + ': ' +
      fmt(whole ? r.total : r.cum[at]) + ' commits' + (whole ? '' : ' so far') + ', ' + fmt(whole ? r.merges : r.cumM[at]) + ' merges, ' +
      fmt(whole ? r.files : r.cumF[at]) + ' file changes. This dot is ' + fmt(n) + (n === 1 ? ' commit, from ' : ' commits, from ') + short(D.days[dot.born]) + '.';
  }
  function point(ev) {
    const b = canvas.getBoundingClientRect(), x = ev.clientX - b.left, y = ev.clientY - b.top, commits = mode === 'commits';
    hover = commits
      ? nearest(commitDots.length, x, y, (i) => { return commitDots[i].born > at ? 0 : shownCA[i]; }, (i) => { return [view.x + view.k * commitDots[i].x, view.y + view.k * commitDots[i].y, commitDots[i].r * view.k]; })
      : nearest(E, x, y, (g) => { return shownA[g]; }, (g) => { return [px(g), py(g), shownR[g] * view.k]; });
    const tip = $('tip'); tip.hidden = hover < 0;
    if (hover >= 0) {
      tip.textContent = commits ? commitTip(commitDots[hover]) : groupTip(hover);
      tip.style.left = Math.max(0, Math.min(x + 12, W - 240)) + 'px'; tip.style.top = (y + 12) + 'px';
    }
    wake();
  }
  canvas.addEventListener('pointermove', point); canvas.addEventListener('pointerdown', point);
  canvas.addEventListener('pointerleave', () => { hover = -1; $('tip').hidden = true; wake(); });
  if (window.ResizeObserver) new ResizeObserver(() => { fit(); drawn = false; wake(); }).observe(canvas.parentNode);
  else addEventListener('resize', () => { fit(); drawn = false; wake(); });
  if (window.IntersectionObserver) new IntersectionObserver((e) => { seen = e[e.length - 1].isIntersecting; if (seen) wake(); }).observe(screen);
  dark.addEventListener('change', () => { if (!compact) charts(); seek(at, true); });

  if (!compact) { charts(); weeks(); }
  fit();
  for (let g = 0; g < E; g++) { const t0 = target(g); shownR[g] = t0[0]; shownA[g] = t0[1]; }
  const q = compact ? null : /[?&]day=(\d+)/.exec(location.search);
  // the plate opens on the last day, so its first frame is the whole fleet in colour
  seek(q ? Math.min(N, +q[1]) : compact ? N - 1 : N);
  if (q) for (let g = 0; g < E; g++) { const t1 = target(g); shownR[g] = t1[0]; shownA[g] = t1[1]; }
  draw(performance.now());
  if (compact) {
    if (!calm.matches) play();
    calm.addEventListener('change', () => { if (calm.matches) stop(); });
  } else if (/[?&]play\b/.test(location.search)) $('play').click();
}
window.mountReplay = mountReplay;
if (document.querySelector('main[data-replay]')) mountReplay(document.querySelector('main[data-replay]'));
