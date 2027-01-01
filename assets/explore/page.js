// Wire the controls, the chart, the sortable table and the CSV button to the URL state.
import { TABLES, MEASURE, DAY_RANGES, DIM_LABEL, loadTable, lastDay, cutRows, aggregate, foldSplits, parseState, stateQuery, defaultState, addDays, csvCell } from './data.js';
import { drawBars, drawLines, formatValue, esc } from './chart.js';

const el = id => document.getElementById(id);
const ac = new AbortController();
const data = {}, meta = {};
const TOP = 15; // rows shown before "Show all"
let state, csvText = '';

const dimLabel = (t, d) => (t === 'prices' && d === 'provider' ? 'Service' : DIM_LABEL[d]);
const fmtDate = iso => new Date(iso + 'T00:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
const uniq = (rows, k) => [...new Set(rows.map(r => r[k]).filter(v => v))].sort();

function fillSelect(sel, options, value) {
  const key = options.map(o => o[0]).join('\u0001');
  if (sel.dataset.opts !== key) { sel.innerHTML = options.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join(''); sel.dataset.opts = key; }
  sel.value = value;
}

function syncControls() {
  const t = TABLES[state.t], rows = data[state.t];
  fillSelect(el('c-table'), Object.keys(TABLES).map(k => [k, TABLES[k].name]), state.t);
  fillSelect(el('c-measure'), t.measures.map(m => [m, MEASURE[m].label]), state.m);
  fillSelect(el('c-rows'), t.dims.map(d => [d, dimLabel(state.t, d)]), state.r);
  fillSelect(el('c-split'), [['', 'None'], ...t.dims.filter(d => d !== state.r).map(d => [d, dimLabel(state.t, d)])], state.s);
  fillSelect(el('c-days'), Object.entries(DAY_RANGES), state.d);
  el('w-range').hidden = state.d !== 'custom';
  el('c-from').value = state.from;
  el('c-to').value = state.to;
  el('l-provider').textContent = dimLabel(state.t, 'provider');
  fillSelect(el('c-provider'), [['', 'All'], ...uniq(rows, 'provider').map(v => [v, v])], state.p);
  fillSelect(el('c-model'), [['', 'All'], ...uniq(rows, 'model').map(v => [v, v])], state.mo);
  fillSelect(el('c-job'), [['', 'All'], ...uniq(rows, 'job_type').map(v => [v, v])], state.j);
  el('w-provider').hidden = !t.filters.includes('provider');
  el('w-model').hidden = !t.filters.includes('model');
  el('w-job').hidden = !t.filters.includes('job_type');
}

function drawChart(rows) {
  const { m, r, s, all } = state, { fmt, add, label } = MEASURE[m], box = el('chart');
  if (r === 'day') {
    const cut = s ? foldSplits(rows, state) : { rows, names: [''] };
    const { groups } = aggregate(cut.rows, state);
    const xs = [...new Set(groups.map(g => g.row))].sort();
    drawLines(box, xs, cut.names.map(n => ({ name: n || label, points: xs.map(x => ({ x, value: groups.find(g => g.row === x && g.split === n)?.value ?? null })) })), fmt);
    return;
  }
  const stacked = Boolean(add && s), cut = stacked ? foldSplits(rows, state) : { rows, names: [] };
  // A share, ratio or median cannot be stacked, so each split gets its own bar.
  const bars = sortGroups(aggregate(rows, stacked ? { ...state, s: '' } : state).groups);
  const parts = stacked ? aggregate(cut.rows, state).groups : [];
  drawBars(box, (all ? bars : bars.slice(0, TOP)).map(g => ({
    label: [g.row || '(none)', g.split].filter(Boolean).join(' · '), value: g.value, n: g.n,
    parts: cut.names.map(n => parts.find(p => p.row === g.row && p.split === n)?.value ?? 0),
  })), { fmt, of: MEASURE[m].of, names: cut.names });
}

function sortGroups(groups) {
  const sign = state.dir === 'asc' ? 1 : -1;
  return [...groups].sort((a, b) => {
    if (state.sort === 'label') return sign * (a.row.localeCompare(b.row) || a.split.localeCompare(b.split));
    if (a.value == null || b.value == null) return (a.value == null) - (b.value == null);
    return sign * (a.value - b.value);
  });
}

function drawTable(rows) {
  const { m, r, s, all } = state, { fmt, add, of } = MEASURE[m];
  const agg = aggregate(rows, state), list = sortGroups(agg.groups);
  const shown = all ? list : list.slice(0, TOP), total = agg.total;
  const totals = fmt !== 'price'; // one mean over list prices and best offers says nothing
  const share = v => (add && total && v != null ? ((v / total) * 100).toFixed(1) + '%' : '—');
  const head = key => {
    const on = state.sort === key;
    return `<button type="button" data-sort="${key}">${key === 'label' ? esc(dimLabel(state.t, r)) : esc(MEASURE[m].label)}${on ? (state.dir === 'asc' ? ' ↑' : ' ↓') : ''}</button>`;
  };
  const ariaSort = key => (state.sort === key ? (state.dir === 'asc' ? 'ascending' : 'descending') : 'none');
  el('cut-table').innerHTML = `<table class="xt"><caption>${esc(TABLES[state.t].name)}, ${esc(MEASURE[m].label)} by ${esc(dimLabel(state.t, r))}${s ? ' and ' + esc(dimLabel(state.t, s)) : ''}</caption>
<thead><tr><th scope="col" aria-sort="${ariaSort('label')}">${head('label')}</th>${s ? `<th scope="col">${esc(dimLabel(state.t, s))}</th>` : ''}<th scope="col" class="num" aria-sort="${ariaSort('value')}">${head('value')}</th>${of ? `<th scope="col" class="num">${of}</th>` : ''}${add ? '<th scope="col" class="num">Share of total</th>' : ''}</tr></thead>
<tbody>${shown.map(g => `<tr><th scope="row">${esc(g.row || '(none)')}</th>${s ? `<td>${esc(g.split || '(none)')}</td>` : ''}<td class="num">${formatValue(g.value, fmt)}</td>${of ? `<td class="num">${formatValue(g.n, 'int')}</td>` : ''}${add ? `<td class="num">${share(g.value)}</td>` : ''}</tr>`).join('')}</tbody>
${totals ? `<tfoot><tr><th scope="row">All rows in this cut</th>${s ? '<td></td>' : ''}<td class="num">${formatValue(total, fmt)}</td>${of ? `<td class="num">${formatValue(agg.n, 'int')}</td>` : ''}${add ? `<td class="num">${total ? '100%' : '—'}</td>` : ''}</tr></tfoot>` : ''}</table>`;
  const more = el('show-all');
  more.hidden = list.length <= TOP;
  more.textContent = all ? `Show the first ${TOP}` : `Show all ${list.length} rows`;
  more.setAttribute('aria-pressed', String(Boolean(all)));
  el('cost-note').textContent = fmt !== 'usd' ? '' : [agg.unknown && `${formatValue(agg.unknown, 'int')} jobs have no recorded cost and are left out.`, agg.floor && `${formatValue(agg.floor, 'int')} jobs ran on plans; their cost here is a minimum.`].filter(Boolean).join(' ');
  el('cut-count').textContent = `${formatValue(list.length, 'int')} rows`;
  const csvRows = [
    [dimLabel(state.t, r), ...(s ? [dimLabel(state.t, s)] : []), MEASURE[m].label, ...(of ? [of] : []), ...(add ? ['Share of total'] : [])],
    ...list.map(g => [g.row, ...(s ? [g.split] : []), g.value, ...(of ? [g.n] : []), ...(add ? [share(g.value)] : [])]),
    ...(!totals ? [] : [['All rows in this cut', ...(s ? [''] : []), total, ...(of ? [agg.n] : []), ...(add ? [total ? '100%' : '—'] : [])]]),
  ];
  csvText = csvRows.map(row => row.map(csvCell).join(',')).join('\n') + '\n';
}

function render() {
  for (const [key, col] of [['p', 'provider'], ['mo', 'model'], ['j', 'job_type']]) if (!data[state.t].some(r => r[col] === state[key])) state[key] = '';
  const t = state.t, last = meta[t].last, rows = cutRows(data[t], state, last);
  syncControls();
  el('range').textContent = `${TABLES[t].name}: ${fmtDate(meta[t].first)} to ${fmtDate(last)}.`;
  drawChart(rows);
  drawTable(rows);
}

function go(next) {
  state = parseState(stateQuery(next));
  history.pushState(null, '', location.pathname + stateQuery(state));
  render();
}

function onControl(key, value) {
  if (key === 'table') return go({ ...defaultState(value), d: state.d, from: state.from, to: state.to });
  if (key === 'days' && value === 'custom' && !state.from) return go({ ...state, d: 'custom', from: addDays(meta[state.t].last, -6), to: meta[state.t].last });
  const map = { measure: 'm', rows: 'r', split: 's', days: 'd', from: 'from', to: 'to', provider: 'p', model: 'mo', job: 'j' };
  go({ ...state, [map[key]]: value });
}

function bind() {
  const { signal } = ac;
  for (const id of ['table', 'measure', 'rows', 'split', 'days', 'from', 'to', 'provider', 'model', 'job']) {
    el('c-' + id).addEventListener('change', e => onControl(id, e.target.value), { signal });
  }
  el('cut-table').addEventListener('click', e => {
    const b = e.target.closest('button[data-sort]');
    if (!b) return;
    const key = b.dataset.sort;
    const dir = state.sort === key ? (state.dir === 'asc' ? 'desc' : 'asc') : key === 'value' ? 'desc' : 'asc';
    go({ ...state, sort: key, dir });
  }, { signal });
  el('show-all').addEventListener('click', () => go({ ...state, all: state.all ? '' : '1' }), { signal });
  el('csv').addEventListener('click', () => {
    const url = URL.createObjectURL(new Blob([csvText], { type: 'text/csv' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: `explore-${state.t}-${state.m}-by-${state.r}.csv` });
    a.click();
    URL.revokeObjectURL(url);
  }, { signal });
  window.addEventListener('popstate', () => { state = parseState(location.search); render(); }, { signal });
  let timer;
  window.addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(render, 150); }, { signal });
}

function cutLinks() {
  const cuts = [
    ['Share of builds landed by provider', { t: 'runs', m: 'landed_share', r: 'provider', d: '7' }],
    ['Cost per landed build by provider', { t: 'runs', m: 'cost_per_landed', r: 'provider', d: 'all' }],
    ['Why jobs failed', { t: 'failures', m: 'jobs', r: 'cause', d: 'all' }],
    ['Jobs a day by provider', { t: 'runs', m: 'jobs', r: 'day', s: 'provider', d: 'all' }],
    ['Writing tokens a second by model', { t: 'speed', m: 'write', r: 'model', d: 'all' }],
    ['Whole-reply tokens a second by model', { t: 'speed', m: 'tps', r: 'model', d: 'all' }],
    ['Kimi K3.1 Pro price by service', { t: 'prices', m: 'sum', r: 'provider', s: '', mo: 'moonshotai/kimi-k3.1-pro', d: 'all' }],
  ];
  el('cut-links').innerHTML = cuts.map(([label, c]) => `<li><a href="${stateQuery({ ...defaultState(c.t), ...c })}">${esc(label)}</a></li>`).join('');
}

function sources() {
  for (const [name, t] of Object.entries(TABLES)) {
    el('src-' + name).textContent = `${fmtDate(meta[name].first)} to ${fmtDate(meta[name].last)}`;
  }
}

async function start() {
  await Promise.all(Object.entries(TABLES).map(async ([name, t]) => {
    data[name] = loadTable(name, await (await fetch(t.file)).text());
    meta[name] = { first: data[name].reduce((m, r) => (!m || r.day < m ? r.day : m), ''), last: lastDay(data[name]) };
  }));
  state = parseState(location.search);
  if (location.search !== stateQuery(state)) history.replaceState(null, '', location.pathname + stateQuery(state));
  bind();
  cutLinks();
  sources();
  render();
  el('loading').hidden = true;
}

start().catch(err => { el('loading').textContent = 'The data did not load. Reload the page.'; console.error(err); });
