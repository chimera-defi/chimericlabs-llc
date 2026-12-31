// Parse the swarm and price CSVs, cut them by day and filter, aggregate, and read or write the URL state.
export const TABLES = {
  runs: { name: 'Runs', file: '../data/swarm_daily.csv', dims: ['provider', 'billing', 'model', 'job_type', 'day'], measures: ['jobs', 'good_share', 'landed', 'landed_share', 'cost', 'cost_per_landed', 'tokens_out', 'tokens_in', 'run_hours'], defaults: { m: 'landed_share', r: 'provider' }, filters: ['provider', 'model', 'job_type'] },
  failures: { name: 'Failures', file: '../data/swarm_failures.csv', dims: ['cause', 'provider', 'job_type', 'day'], measures: ['jobs'], defaults: { m: 'jobs', r: 'cause' }, filters: ['provider', 'job_type'] },
  speed: { name: 'Speed', file: '../data/swarm_speed.csv', dims: ['provider', 'model', 'route', 'day'], measures: ['write', 'tps', 'runs'], defaults: { m: 'write', r: 'provider' }, filters: ['provider', 'model'] },
  prices: { name: 'Prices', file: '../data/prices.csv', dims: ['provider', 'model', 'kind', 'day'], measures: ['in', 'out', 'sum'], defaults: { m: 'sum', r: 'model', s: 'kind' }, filters: ['provider', 'model'] },
};
export const DIM_LABEL = { provider: 'Provider', billing: 'How paid', model: 'Model', job_type: 'Job type', day: 'Day', cause: 'Cause', route: 'Route', kind: 'Price type' };
export const MEASURE = {
  jobs: { label: 'Jobs', add: true, fmt: 'int' }, good_share: { label: 'Share that worked', fmt: 'pct', of: 'Jobs' },
  landed: { label: 'Builds landed', add: true, fmt: 'int' }, landed_share: { label: 'Share of builds landed', fmt: 'pct', of: 'Builds' },
  cost: { label: 'Cost (USD)', add: true, fmt: 'usd' }, cost_per_landed: { label: 'Cost per landed build (USD)', fmt: 'usd', of: 'Builds landed' },
  tokens_out: { label: 'Tokens out', add: true, fmt: 'compact' }, tokens_in: { label: 'Tokens in, not cached', add: true, fmt: 'compact' },
  run_hours: { label: 'Run hours', add: true, fmt: 'hours' }, write: { label: 'Median writing tokens a second', fmt: 'tps', of: 'Runs' }, tps: { label: 'Median whole-reply tokens a second', fmt: 'tps', of: 'Runs' }, runs: { label: 'Runs', add: true, fmt: 'int' },
  in: { label: 'Mean input price (USD per 1M tokens)', fmt: 'price', of: 'Prices read' }, out: { label: 'Mean output price (USD per 1M tokens)', fmt: 'price', of: 'Prices read' },
  sum: { label: 'Mean input plus output price (USD per 1M tokens)', fmt: 'price', of: 'Prices read' },
};
export const DAY_RANGES = { last: 'Last day', 7: 'Last 7 days', all: 'All days', custom: 'From and to' };

export function parseCsv(text) {
  const rows = [];
  let row = [], field = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(field); field = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(field); field = '';
      if (row.length > 1 || row[0] !== '') rows.push(row);
      row = [];
    } else field += c;
  }
  if (field !== '' || row.length) { row.push(field); rows.push(row); }
  const [head, ...body] = rows;
  return body.map(r => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ''])));
}

const num = s => (s === '' || s == null ? null : Number(s));

// Each table is normalised to the same field names the cut and the filters use.
const NORMAL = {
  runs: r => ({ day: r.date, provider: r.provider, billing: r.billing, model: r.model, job_type: r.job_type, jobs: num(r.jobs), good: num(r.good_jobs), builds: num(r.builds), landed: num(r.landed_builds), minutes: num(r.run_minutes), tokens_out: num(r.tokens_out), tokens_in: num(r.tokens_fresh_in), cost: num(r.cost_usd), basis: r.cost_basis }),
  failures: r => ({ day: r.date, provider: r.provider, job_type: r.job_type, cause: r.cause, jobs: num(r.jobs) }),
  speed: r => ({ day: r.date, provider: r.provider, model: r.model, route: r.route, runs: num(r.runs), tps: num(r.median_tps), writeRuns: num(r.write_runs), write: num(r.median_write_tps) }),
  prices: r => { const i = num(r.in_usd), o = num(r.out_usd); return { day: r.read_utc.slice(0, 10), read: r.read_utc, provider: r.service, model: r.model, kind: r.kind, in: i, out: o, sum: i != null && o != null ? i + o : null }; },
};

// Prices keep one read per service, model, type and day: the latest one that day.
export function latestPerDay(rows) {
  const last = new Map();
  for (const r of rows) {
    const k = [r.day, r.provider, r.model, r.kind].join('|');
    if (!last.has(k) || r.read > last.get(k).read) last.set(k, r);
  }
  return [...last.values()];
}

export function loadTable(name, text) {
  const rows = parseCsv(text).map(NORMAL[name]);
  return name === 'prices' ? latestPerDay(rows) : rows;
}

export function lastDay(rows) {
  return rows.reduce((m, r) => (r.day > m ? r.day : m), '');
}

export function addDays(iso, n) {
  const d = new Date(iso + 'T00:00:00Z');
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function dayWindow(state, last) {
  if (state.d === 'all') return { from: '', to: '' };
  if (state.d === 'last') return { from: last, to: last };
  if (state.d === 'custom') return { from: state.from, to: state.to };
  return { from: addDays(last, 1 - Number(state.d)), to: last };
}

export function cutRows(rows, state, last) {
  const { from, to } = dayWindow(state, last);
  return rows.filter(r => (!from || r.day >= from) && (!to || r.day <= to)
    && (!state.p || r.provider === state.p) && (!state.mo || r.model === state.mo) && (!state.j || r.job_type === state.j));
}

const ratio = (a, b) => (b ? a / b : null);
const sumOf = (rows, k) => rows.reduce((s, r) => s + (r[k] ?? 0), 0);

export function weightedMedian(pairs) {
  const live = pairs.filter(([v, w]) => v != null && w > 0).sort((a, b) => a[0] - b[0]);
  const total = live.reduce((s, [, w]) => s + w, 0);
  let cum = 0;
  for (const [v, w] of live) { cum += w; if (cum * 2 >= total) return v; }
  return null;
}

// Ratios come from sums; cost measures use only rows with a recorded cost; null means nothing to show.
export function measureValue(m, rows) {
  const known = rows.filter(r => r.cost != null);
  switch (m) {
    case 'jobs': return sumOf(rows, 'jobs');
    case 'good_share': return ratio(sumOf(rows, 'good'), sumOf(rows, 'jobs'));
    case 'landed': return sumOf(rows, 'landed');
    case 'landed_share': return ratio(sumOf(rows, 'landed'), sumOf(rows, 'builds'));
    case 'cost': return known.length ? sumOf(known, 'cost') : null;
    // under half the jobs priced means unknown, as in scripts/swarm_window.py
    case 'cost_per_landed': return 2 * sumOf(known, 'jobs') < sumOf(rows, 'jobs') ? null : ratio(sumOf(known, 'cost'), sumOf(known, 'landed'));
    case 'tokens_out': return sumOf(rows, 'tokens_out');
    case 'tokens_in': return sumOf(rows, 'tokens_in');
    case 'run_hours': return sumOf(rows, 'minutes') / 60;
    case 'write': return weightedMedian(rows.map(r => [r.write, r.writeRuns]));
    case 'tps': return weightedMedian(rows.map(r => [r.tps, r.runs]));
    case 'runs': return sumOf(rows, 'runs');
    case 'in': case 'out': case 'sum': {
      const vals = rows.map(r => r[m]).filter(v => v != null);
      return vals.length ? vals.reduce((s, v) => s + v, 0) / vals.length : null;
    }
    default: return null;
  }
}

// How many jobs, builds, runs or reads a share, ratio or median rests on.
export function sampleSize(m, rows) {
  switch (m) {
    case 'good_share': return sumOf(rows, 'jobs');
    case 'landed_share': return sumOf(rows, 'builds');
    case 'cost_per_landed': return sumOf(rows.filter(r => r.cost != null), 'landed');
    case 'write': return sumOf(rows, 'writeRuns');
    case 'tps': return sumOf(rows, 'runs');
    case 'in': case 'out': case 'sum': return rows.filter(r => r[m] != null).length;
    default: return null;
  }
}

// A chart has four series colours, so the smaller splits are recounted together as Other.
export function foldSplits(rows, state, keep = 4) {
  const size = MEASURE[state.m].add ? measureValue : sampleSize;
  const names = aggregate(rows, { ...state, r: state.s, s: '' }).groups.map(g => g.row)
    .map(n => [n, size(state.m, rows.filter(r => r[state.s] === n)) ?? 0]).sort((a, b) => b[1] - a[1]).map(([n]) => n);
  if (names.length <= keep + 1) return { rows, names };
  const top = names.filter(n => n !== 'Other').slice(0, keep);
  return { rows: rows.map(r => (top.includes(r[state.s]) ? r : { ...r, [state.s]: 'Other' })), names: [...top, 'Other'] };
}

// Groups rows by the row dimension, and by the split dimension when one is set.
export function aggregate(rows, state) {
  const groups = new Map();
  for (const r of rows) {
    const row = r[state.r], split = state.s ? r[state.s] : '';
    const key = row + '\u0001' + split;
    if (!groups.has(key)) groups.set(key, { row, split, rows: [] });
    groups.get(key).rows.push(r);
  }
  const list = [...groups.values()].map(g => ({ row: g.row, split: g.split, value: measureValue(state.m, g.rows), n: sampleSize(state.m, g.rows), rows: g.rows.length }));
  return { groups: list, total: measureValue(state.m, rows), n: sampleSize(state.m, rows), unknown: sumOf(rows.filter(r => r.cost === null), 'jobs'), floor: sumOf(rows.filter(r => r.basis === 'plan (at least)'), 'jobs') };
}

export function defaultState(t) {
  const d = TABLES[t].defaults;
  return { t, m: d.m, r: d.r, s: d.s || '', d: '7', from: '', to: '', p: '', mo: '', j: '', sort: 'value', dir: 'desc', all: '' };
}

// Only the choices that differ from the defaults go in the URL, so a cut is short to link.
export function parseState(search) {
  const q = new URLSearchParams(search);
  const t = TABLES[q.get('t')] ? q.get('t') : 'runs';
  const base = defaultState(t);
  const pick = (key, allowed) => (allowed.includes(q.get(key)) ? q.get(key) : base[key]);
  const dims = TABLES[t].dims, r = pick('r', dims);
  const state = {
    t, m: pick('m', TABLES[t].measures), r, s: pick('s', ['', ...dims.filter(x => x !== r)]),
    d: pick('d', ['last', '7', 'all', 'custom']), from: q.get('from') || '', to: q.get('to') || '',
    p: q.get('p') || '', mo: q.get('mo') || '', j: q.get('j') || '', sort: pick('sort', ['value', 'label']), dir: pick('dir', ['asc', 'desc']), all: q.get('all') === '1' ? '1' : '',
  };
  if (state.s === r) state.s = '';
  return state;
}

export function stateQuery(state) {
  const base = defaultState(state.t);
  const q = new URLSearchParams();
  if (state.t !== 'runs') q.set('t', state.t);
  for (const k of Object.keys(base)) if (k !== 't' && state[k] !== base[k] && (state[k] !== '' || base[k])) q.set(k, state[k]);
  const s = q.toString();
  return s ? '?' + s : '';
}

export function csvCell(v) {
  const s = v == null ? '' : String(v);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}
