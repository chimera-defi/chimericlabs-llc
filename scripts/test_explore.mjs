// node --test scripts/test_explore.mjs: parsing, sums, ratios with a blank cost, day windows, medians and URL state.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseCsv, loadTable, lastDay, addDays, dayWindow, cutRows, measureValue, sampleSize, foldSplits, aggregate, weightedMedian, parseState, stateQuery, defaultState, csvCell } from '../assets/explore/data.js';
import { formatValue, esc, drawLines } from '../assets/explore/chart.js';

// Five runs: Alpha has a blank cost on a build row that did land, so cost ratios must skip it.
const RUNS = `date,provider,billing,model,job_type,jobs,good_jobs,builds,landed_builds,run_minutes,jobs_with_tokens,tokens_fresh_in,tokens_cache_read,tokens_out,cost_usd,cost_basis
2026-12-01,Alpha,pay as you go,m1,build,10,8,10,6,60,10,1000,0,500,2.00,metered
2026-12-01,Beta,free,m2,build,5,2,5,1,30,5,200,0,100,,not recorded
2026-12-02,Alpha,pay as you go,m1,build,20,10,20,10,120,20,3000,0,1500,4.00,metered
2026-12-02,Alpha,pay as you go,m1,build,4,4,4,4,12,4,400,0,40,,not recorded
2026-12-03,Beta,free,m2,build,6,6,6,3,30,6,300,0,200,0.00,free
`;
const runs = loadTable('runs', RUNS);
const last = lastDay(runs);
const st = (over) => ({ ...defaultState('runs'), ...over });

test('parseCsv handles quoted commas and blank cells', () => {
  assert.deepEqual(parseCsv('a,b,c\n"x, y",2,\n'), [{ a: 'x, y', b: '2', c: '' }]);
  assert.deepEqual(parseCsv('a\n"say ""hi"""\n'), [{ a: 'say "hi"' }]);
});

test('loadTable keeps a blank cost as null and a recorded 0 as 0', () => {
  assert.equal(runs.length, 5);
  assert.deepEqual(runs.map(r => r.cost), [2, null, 4, null, 0]);
  assert.equal(last, '2026-12-03');
});

test('sums add up across rows', () => {
  assert.equal(measureValue('jobs', runs), 45);
  assert.equal(measureValue('landed', runs), 24);
  assert.equal(measureValue('tokens_in', runs), 4900);
  assert.equal(measureValue('run_hours', runs), 252 / 60);
});

test('share of builds landed comes from sums, not an average of shares', () => {
  const alpha = runs.filter(r => r.provider === 'Alpha');
  // (6+10+4) / (10+20+4) = 20/34; averaging the three row shares would give 0.8
  assert.ok(Math.abs(measureValue('landed_share', alpha) - 20 / 34) < 1e-12);
});

test('share that worked uses good jobs over jobs', () => {
  assert.ok(Math.abs(measureValue('good_share', runs.filter(r => r.provider === 'Alpha')) - 22 / 34) < 1e-12);
});

test('cost counts only recorded rows, and cost per landed build skips the blank one', () => {
  const alpha = runs.filter(r => r.provider === 'Alpha');
  assert.equal(measureValue('cost', alpha), 6);
  // known cost rows landed 6+10 = 16, not 20: the blank-cost row with 4 landed is left out
  assert.equal(measureValue('cost_per_landed', alpha), 6 / 16);
});

test('a group with no recorded cost reads as null, and a recorded 0 stays 0', () => {
  assert.equal(measureValue('cost', [runs[1]]), null);
  assert.equal(measureValue('cost', [runs[4]]), 0);
  assert.equal(formatValue(null, 'usd'), '—');
  assert.equal(formatValue(0.0151, 'usd'), '$0.015');
  assert.equal(formatValue(0, 'usd'), '$0.00');
});

test('aggregate groups by the row dimension and the split dimension', () => {
  const byProvider = aggregate(runs, st({ r: 'provider' }));
  assert.deepEqual(byProvider.groups.map(g => [g.row, g.rows]), [['Alpha', 3], ['Beta', 2]]);
  const split = aggregate(runs, st({ r: 'provider', s: 'billing' }));
  assert.equal(split.groups.length, 2);
  assert.equal(split.groups.find(g => g.row === 'Beta' && g.split === 'free').rows, 2);
  assert.equal(byProvider.unknown, 9); // jobs, not rows
});

test('sample sizes sit under every share and ratio', () => {
  assert.equal(sampleSize('landed_share', runs), 45);
  assert.equal(sampleSize('cost_per_landed', runs), 19);
  assert.equal(sampleSize('jobs', runs), null);
});

test('splits past the colours are recounted as Other, with nothing lost', () => {
  const rows = [50, 40, 30, 20, 10, 5].map((jobs, i) => ({ ...runs[0], provider: 'P' + i, jobs }));
  const cut = foldSplits(rows, st({ m: 'jobs', r: 'day', s: 'provider' }));
  assert.deepEqual(cut.names, ['P0', 'P1', 'P2', 'P3', 'Other']);
  assert.equal(aggregate(cut.rows, st({ m: 'jobs', r: 'day', s: 'provider' })).groups.find(g => g.split === 'Other').value, 15);
});

test('a split named Other keeps one Other series when smaller splits fold', () => {
  const rows = [50, 40, 30, 20, 10, 5].map((jobs, i) => ({ ...runs[0], provider: i === 1 ? 'Other' : 'P' + i, jobs }));
  const cut = foldSplits(rows, st({ m: 'jobs', r: 'day', s: 'provider' }));
  assert.deepEqual(cut.names, ['P0', 'P2', 'P3', 'P4', 'Other']);
  assert.equal(aggregate(cut.rows, st({ m: 'jobs', r: 'day', s: 'provider' })).groups.find(g => g.split === 'Other').value, 45);
});

test('day windows: last day, 7 days, all, and from/to', () => {
  assert.equal(addDays('2026-12-01', -1), '2026-11-30');
  assert.deepEqual(dayWindow(st({ d: 'last' }), last), { from: '2026-12-03', to: '2026-12-03' });
  assert.deepEqual(dayWindow(st({ d: '7' }), '2026-12-30'), { from: '2026-12-24', to: '2026-12-30' });
  assert.deepEqual(dayWindow(st({ d: 'all' }), last), { from: '', to: '' });
  assert.equal(cutRows(runs, st({ d: 'last' }), last).length, 1);
  assert.equal(cutRows(runs, st({ d: 'custom', from: '2026-12-02', to: '2026-12-02' }), last).length, 2);
  assert.equal(cutRows(runs, st({ d: '7' }), last).length, 5);
});

test('filters by provider, model and job type narrow the cut', () => {
  assert.equal(cutRows(runs, st({ d: 'all', p: 'Beta' }), last).length, 2);
  assert.equal(cutRows(runs, st({ d: 'all', mo: 'm1', j: 'build' }), last).length, 3);
});

test('median tokens a second weights each day by its runs', () => {
  // unweighted median of 60,70,90 is 70; weighted by runs 1,1,8 it is 90
  assert.equal(weightedMedian([[60, 1], [70, 1], [90, 8]]), 90);
  assert.equal(measureValue('tps', [{ tps: 60, runs: 1 }, { tps: 70, runs: 1 }, { tps: 90, runs: 8 }]), 90);
});

test('prices keep the latest read per service, model and day', () => {
  const prices = loadTable('prices', `read_utc,service,model,kind,in_usd,out_usd,cached_in_usd,median_discount_pct,offers,sellers,source
2026-12-05T08:00Z,Svc,m,list,1,2,,,,,u
2026-12-05T20:00Z,Svc,m,list,1.5,3,,,,,u
2026-12-06T09:00Z,Svc,m,list,1,2,,,,,u
`);
  assert.equal(prices.length, 2);
  assert.equal(prices.find(r => r.day === '2026-12-05').in, 1.5);
  assert.equal(measureValue('sum', prices), (4.5 + 3) / 2);
});

test('blank price cells leave sum null, so a mean rests on the reads it has', () => {
  const prices = loadTable('prices', `read_utc,service,model,kind,in_usd,out_usd
2026-12-05T08:00Z,S,m,list,,
2026-12-05T08:00Z,U,m,list,,5
2026-12-05T08:00Z,T,m,list,2,3
`);
  assert.deepEqual(prices.map(r => r.sum), [null, null, 5]);
  assert.equal(measureValue('sum', prices), 5);
  assert.equal(sampleSize('sum', prices), 1);
  assert.equal(sampleSize('out', prices), 2);
});

test('list prices and best offers stay apart unless asked', () => {
  const prices = loadTable('prices', `read_utc,service,model,kind,in_usd,out_usd,cached_in_usd,median_discount_pct,offers,sellers,source
2026-12-05T08:00Z,Svc,m,list,1,9,,,,,u
2026-12-05T08:00Z,Market,m,best offer,1,1,,,,,u
`);
  assert.deepEqual(aggregate(prices, defaultState('prices')).groups.map(g => [g.split, g.value]), [['list', 10], ['best offer', 2]]);
  assert.equal(parseState('?t=prices&s=').s, '');
  assert.equal(stateQuery(parseState('?t=prices&s=')), '?t=prices&s=');
  assert.equal(parseState('?t=prices&r=kind').s, '');
});

test('URL state: defaults stay out of the query, cuts round-trip, bad values fall back', () => {
  assert.equal(stateQuery(defaultState('runs')), '');
  assert.equal(stateQuery(parseState('?t=runs&m=landed_share&r=provider&d=7')), '');
  assert.equal(stateQuery(parseState('?t=runs&m=cost_per_landed&d=all')), '?m=cost_per_landed&d=all');
  assert.equal(stateQuery(parseState('?t=prices&m=sum&d=all&mo=kimi')), '?t=prices&d=all&mo=kimi');
  const s = parseState('?t=runs&r=day&s=day&d=custom&from=2026-12-01&to=2026-12-02&all=1');
  assert.equal(s.s, '');
  assert.equal(stateQuery(s), '?r=day&d=custom&from=2026-12-01&to=2026-12-02&all=1');
  const bad = parseState('?t=bogus&m=nope&r=zzz&d=9');
  assert.deepEqual([bad.t, bad.m, bad.r, bad.d], ['runs', 'landed_share', 'provider', '7']);
});

test('CSV cells quote commas and quotes; HTML is escaped', () => {
  assert.equal(csvCell('a,b'), '"a,b"');
  assert.equal(csvCell('say "x"'), '"say ""x"""');
  assert.equal(esc('<b>&</b>'), '&lt;b&gt;&amp;&lt;/b&gt;');
});

test('explore page shows the custom from and to dates in its inputs', async () => {
  const csv = {
    '../data/swarm_daily.csv': RUNS,
    '../data/swarm_failures.csv': 'date,provider,job_type,cause,jobs\n2026-12-03,Beta,build,timeout,1\n',
    '../data/swarm_speed.csv': 'date,provider,model,route,runs,median_tps\n2026-12-03,Alpha,m1,api,5,60\n',
    '../data/prices.csv': 'read_utc,service,model,kind,in_usd,out_usd\n2026-12-03T08:00Z,Svc,m1,list,1,2\n',
  };
  const made = {};
  const make = id => ({ id, innerHTML: '', textContent: '', hidden: false, value: '', dataset: {}, setAttribute(k, v) { this[k] = v; }, addEventListener() {}, closest() { return null; } });
  globalThis.document = { getElementById: id => (made[id] ??= make(id)), createElement: () => make('') };
  globalThis.location = { search: '?d=custom&from=2026-12-02&to=2026-12-03', pathname: '/research/explore/' };
  globalThis.history = { replaceState() {}, pushState() {} };
  globalThis.window = { addEventListener() {} };
  globalThis.fetch = async url => ({ text: async () => csv[url] });
  await import('../assets/explore/page.js?custom-dates');
  for (let i = 0; i < 100 && !made.loading.hidden; i++) await new Promise(resolve => setTimeout(resolve, 10));
  assert.equal(made.loading.hidden, true);
  assert.equal(made['c-from'].value, '2026-12-02');
  assert.equal(made['c-to'].value, '2026-12-03');
});

test('a line named Other keeps the colour its legend swatch shows', () => {
  const el = { clientWidth: 600 };
  drawLines(el, ['2026-12-01', '2026-12-02'], [
    { name: 'Other', points: [{ x: '2026-12-01', value: 1 }, { x: '2026-12-02', value: 2 }] },
    { name: 'Alpha', points: [{ x: '2026-12-01', value: 2 }, { x: '2026-12-02', value: 1 }] },
  ], 'int');
  assert.match(el.innerHTML, /<i style="background:var\(--series-5\)"><\/i>Other/);
  assert.match(el.innerHTML, /<polyline[^>]*style="stroke:var\(--series-5\)"/);
});
