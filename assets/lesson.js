// Lesson widgets for research/abc/* pages. Each .w[data-w] holds a static worked example; this module adds
// controls beside it and swaps the static text for the live result. No dependencies, no network.
export const fac = (n) => {
  const f = [];
  for (let d = 2; d * d <= n; d += d === 2 ? 1 : 2) {
    let e = 0;
    while (n % d === 0) { n /= d; e++; }
    if (e) f.push([d, e]);
  }
  if (n > 1) f.push([n, 1]);
  return f;
};
export const rad = (n) => fac(n).reduce((r, [p]) => r * p, 1);
const gcd = (a, b) => (b ? gcd(b, a % b) : a);
const expr = (n) => fac(n).flatMap(([p, e]) => Array(e).fill(p)).join(' &times; ') || '1 (no primes)';
const fmt = (n) => Number(n).toLocaleString('en-US');
const bfmt = (b) => b.toLocaleString('en-US');
const power = (c, r) => Math.log(c) / Math.log(r);

// Sums a + b = c, 0 < a < b, no shared prime, c <= N, where c is bigger than rad(abc).
export const hunt = (N) => {
  const rd = new Uint32Array(N + 1).fill(1), ph = Uint32Array.from({ length: N + 1 }, (v, i) => i);
  for (let i = 2; i <= N; i++) {
    if (rd[i] !== 1) continue;
    for (let j = i; j <= N; j += i) { rd[j] *= i; ph[j] -= ph[j] / i; }
  }
  let total = 0;
  const hits = [], sums = new Float64Array(N + 1);
  for (let c = 3; c <= N; c++) {
    total += ph[c] / 2;
    sums[c] = total;
    for (let a = 1; 2 * a < c; a++) {
      const r = rd[a] * rd[c - a] * rd[c];
      if (r < c && gcd(a, c - a) === 1) hits.push({ a, b: c - a, c, r, q: power(c, r) });
    }
  }
  return { total, sums, hits: hits.sort((x, y) => y.q - x.q) };
};

const row = (n) => `<tr><th scope="row">${fmt(n)}</th><td>${expr(n)}</td><td>${fmt(rad(n))}</td></tr>`;
const bars = (c, r, rb) => {
  const w = (x) => Math.max(4, Math.round(100 * Math.log(x) / Math.log(Math.max(c, r))));
  return `<p>Bar lengths use a log scale: top is c, below is rad.</p><div class="bar" role="img" aria-label="c = ${fmt(c)}, bar ${w(c)} percent"><i style="width:${w(c)}%"></i></div><div class="bar alt" role="img" aria-label="rad = ${bfmt(rb)}, bar ${w(r)} percent"><i style="width:${w(r)}%"></i></div>`;
};
export const abcOut = (a, b) => {
  const c = a + b, g = gcd(a, b);
  if (g > 1) return `<p>${fmt(a)} and ${fmt(b)} share the prime ${fac(g)[0][0]}, so this is not the kind of sum abc talks about. Divide the shared part out first: try ${fmt(a / g)} + ${fmt(b / g)}.</p>`;
  const r = rad(a) * rad(b) * rad(c), rb = BigInt(rad(a)) * BigInt(rad(b)) * BigInt(rad(c)), cb = BigInt(c);
  const verdict = cb > rb
    ? `c = ${fmt(c)} beats rad = ${bfmt(rb)}: it is ${(c / r).toFixed(2)} times bigger, the same as rad to the power ${power(c, r).toFixed(2)}.`
    : cb === rb ? `c = ${fmt(c)} and rad = ${bfmt(rb)} are equal.`
    : `c = ${fmt(c)} is below rad = ${bfmt(rb)}: rad is ${(r / c).toFixed(2)} times bigger.`;
  return `<table><thead><tr><th scope="col">Number</th><th scope="col">As primes</th><th scope="col">rad</th></tr></thead><tbody>${row(a)}${row(b)}${row(c)}</tbody></table>
<p>rad(${fmt(a)} &middot; ${fmt(b)} &middot; ${fmt(c)}) = ${bfmt(rb)}: each different prime once.</p><p class="big">${verdict}</p>${bars(c, r, rb)}`;
};
let cache;
const all = () => (cache ??= hunt(10000));
const huntOut = (N) => {
  const { sums, hits: every } = all(), total = sums[N], hits = every.filter((x) => x.c <= N);
  const rows = hits.slice(0, 5).map((x) => `<tr><th scope="row">${fmt(x.a)} + ${fmt(x.b)} = ${fmt(x.c)}</th><td>${(x.c / x.r).toFixed(1)}</td><td>${x.q.toFixed(2)}</td></tr>`).join('');
  return `<p class="big">${fmt(hits.length)} of ${fmt(total)} sums up to c = ${fmt(N)} have c bigger than rad.</p>
<table><thead><tr><th scope="col">Top five</th><th scope="col">c &divide; rad</th><th scope="col">Power of rad</th></tr></thead><tbody>${rows}</tbody></table>`;
};
const expOut = (n) => {
  const p = 1 + 1 / (n + 1), k = all().hits.filter((x) => x.q > p).length;
  return `<p class="big">n = ${n}: the power on rad is ${p.toFixed(3)}.</p><p>${fmt(k)} of the sums up to 10,000 have c bigger than rad to that power. Sums like these are why the formula needs a constant K. The closer the power is to 1, the more of them K has to cover.</p>`;
};
const fermatOut = (m) => m <= 3
  ? `<p class="big">m = ${m}: nothing follows.</p><p>With m = 3, z<sup>3</sup> is no bigger than z<sup>3.3</sup>, so abc says nothing here.</p>`
  : `<p class="big">m = ${m}: z &lt; K<sup>${(1 / (m - 3.3)).toFixed(3)}</sup>.</p><p>The sum is x<sup>m</sup> + y<sup>m</sup> = z<sup>m</sup>, with x, y and z sharing no prime. Its rad is at most x &middot; y &middot; z, which is below z<sup>3</sup>. Take the claim with its power set to 1.1 (that is n = 9, so K is the constant for n = 9). Then z<sup>${m}</sup> &le; K &middot; z<sup>3.3</sup>, so z<sup>${(m - 3.3).toFixed(1)}</sup> &le; K. The bigger m is, the smaller the limit on z. But K is a tower of 2s, so z is squeezed only for astronomically large m.</p>`;
const freyOut = (a, b) => {
  const g = gcd(a, b);
  if (g > 1) return `<p>${fmt(a)} and ${fmt(b)} share the prime ${fac(g)[0][0]}. Frey&rsquo;s recipe wants a sum with no shared prime, so divide it out first: try ${fmt(a / g)} + ${fmt(b / g)}.</p>`;
  const c = a + b, n = BigInt(a) * BigInt(b) * BigInt(c), r = rad(a) * rad(b) * rad(c), delta = 16n * n * n, r6 = BigInt(r) ** 6n;
  const times = Number(delta) / Number(r6), disp = (x) => { const a2 = Math.abs(x); return a2 > 9e15 ? x.toExponential(2) : x.toFixed(1); };
  const verdict = delta >= r6 ? `&Delta; is ${disp(times)} times bigger than rad<sup>6</sup>.` : `&Delta; is ${disp(1 / times)} times smaller than rad<sup>6</sup>.`;
  return `<table><tbody><tr><th scope="row">abc</th><td>${fmt(a)} &times; ${fmt(b)} &times; ${fmt(c)} = ${bfmt(n)}</td></tr>
<tr><th scope="row">&Delta; = 16(abc)&sup2;</th><td>${bfmt(delta)}</td></tr>
<tr><th scope="row">N (about rad(abc))</th><td>${fmt(r)}</td></tr>
<tr><th scope="row">rad<sup>6</sup></th><td>${bfmt(r6)}</td></tr></tbody></table>
<p class="big">${verdict}</p><p>That is rad to the power ${(Math.log(Number(delta)) / Math.log(r)).toFixed(2)}.</p>`;
};
const rootOf = { 2: ['&radic;2', Math.SQRT2], 3: ['&sup3;&radic;2', Math.cbrt(2)] };
const approxOut = (k, Q) => {
  const [name, x] = rootOf[k], recs = [];
  let best = Infinity;
  for (let q = 1; q <= Q; q++) {
    const p = Math.round(x * q), err = Math.abs(x - p / q);
    if (err < best - 1e-12) { best = err; recs.push({ p, q, err }); }
  }
  const { p, q, err } = recs.at(-1), limit = 1 / (q * q);
  return `<p class="big">Best fraction with denominator up to ${Q}: ${p}/${q}.</p>
<p>${name} is about ${x.toFixed(5)}, and ${p}/${q} is about ${(p / q).toFixed(5)}. The gap is ${err.toPrecision(2)}, and 1/${q}&sup2; is ${limit.toPrecision(2)}. ${err < limit ? 'The gap is smaller, so it beats 1/q&sup2;.' : 'The gap is not smaller, so it does not beat 1/q&sup2;.'}</p>
<p>Each new record on the way: ${recs.map((r) => `${r.p}/${r.q}`).join(', ')}.</p>`;
};
const skolemOut = ([w0, w1, w2]) => {
  const w = [w0, w1, w2];
  while (w.length < 12) w.push(2 * w.at(-1) - 3 * w.at(-2) + 2 * w.at(-3));
  const zeros = w.flatMap((v, n) => (v === 0 ? [n] : []));
  const shown = w.map((v) => (v === 0 ? '<strong>0</strong>' : fmt(v).replace('-', '&minus;'))).join(', ');
  return `<p>w(n) = 2w(n&minus;1) &minus; 3w(n&minus;2) + 2w(n&minus;3), first 12 terms (n = 0 to 11):</p><p class="big">${shown}</p>
<p>${zeros.length ? `It hits zero at n = ${zeros.join(', ')}.` : 'It does not hit zero in these 12 terms.'}</p>`;
};

// field: [name, label, default, min, max]; presets: [label, ...values]; range: a slider, computed on release.
export const widgets = {
  factor: { fields: [['n', 'Number', 60, 2, 999999]], presets: [['12'], ['72'], ['30'], ['60']], out: ([n]) => `<p class="big">${fmt(n)} = ${expr(n)}</p><p>rad(${fmt(n)}) = ${fmt(rad(n))}</p>` },
  abc: { fields: [['a', 'a', 3, 1, 9999999], ['b', 'b', 125, 1, 9999999]], presets: [['2 + 9', 2, 9], ['1 + 8', 1, 8], ['1 + 80', 1, 80], ['3 + 125', 3, 125], ['1 + 4374', 1, 4374]], out: ([a, b]) => abcOut(a, b) },
  hits: { fields: [['N', 'Largest c', 1000, 100, 10000]], range: true, heavy: true, out: ([N]) => huntOut(N) },
  exp: { fields: [['n', 'n', 3, 1, 99]], range: true, heavy: true, out: ([n]) => expOut(n) },
  frey: { fields: [['a', 'a', 1, 1, 9999], ['b', 'b', 8, 1, 9999]], presets: [['1 + 8', 1, 8], ['1 + 4374', 1, 4374], ['3 + 125', 3, 125]], out: ([a, b]) => freyOut(a, b) },
  approx: { fields: [['k', 'Root (2 = square root, 3 = cube root)', 2, 2, 3], ['Q', 'Largest denominator', 30, 1, 200]], presets: [['Square root of 2', 2, 30], ['Cube root of 2', 3, 30]], out: ([k, Q]) => approxOut(k, Q) },
  skolem: { fields: [['w0', 'w(0)', 1, -9, 9], ['w1', 'w(1)', 1, -9, 9], ['w2', 'w(2)', 0, -9, 9]], presets: [['1, 1, 0', 1, 1, 0], ['1, 2, 3', 1, 2, 3]], out: skolemOut },
  fermat: { fields: [['m', 'Power m', 10, 3, 60]], range: true, out: ([m]) => fermatOut(m) },
};

const idle = (fn) => (globalThis.requestIdleCallback ?? setTimeout)(fn);

const build = (w, def) => {
  const live = Object.assign(document.createElement('div'), { className: 'w-live' });
  const form = document.createElement('form'), out = Object.assign(document.createElement('div'), { className: 'w-out' });
  form.addEventListener('submit', (e) => e.preventDefault());
  const init = w.dataset.v?.split(',') ?? [];
  const inputs = def.fields.map(([name, label, dflt, min, max], i) => {
    const value = init[i] ?? dflt, l = document.createElement('label'), input = document.createElement('input'), shown = document.createElement('output');
    Object.assign(input, { type: def.range ? 'range' : 'number', name, min, max, value, step: 1 });
    shown.textContent = value;
    l.append(`${label} `, ...(def.range ? [shown] : []), input);
    form.append(l);
    input.addEventListener('input', () => { shown.textContent = input.value; if (!def.range) show(false); });
    input.addEventListener('change', () => { shown.textContent = input.value; show(); });
    return input;
  });
  // Leave the field editable while typing; clamp and write back only on change so partial input is not mangled.
  const show = (writeBack = true) => {
    const num = (i) => { const n = Math.floor(+i.value); return i.value === '' || Number.isNaN(n) ? +i.min : Math.max(+i.min, Math.min(+i.max, n)); };
    const vals = inputs.map(num);
    if (writeBack) inputs.forEach((input, i) => { input.value = vals[i]; });
    out.innerHTML = def.out(vals);
    out.setAttribute('aria-live', 'polite');
  };
  live.append(form);
  if (def.presets) {
    const chips = Object.assign(document.createElement('div'), { className: 'chips' });
    for (const [label, ...vals] of def.presets) {
      const b = Object.assign(document.createElement('button'), { type: 'button', textContent: label });
      b.addEventListener('click', () => {
        for (const [i, v] of (vals.length ? vals : [label]).entries()) inputs[i].value = v;
        show();
      });
      chips.append(b);
    }
    live.append(chips);
  }
  live.append(out);
  w.append(live);
  // Heavy widgets render when the browser is idle; the static example stays visible until then.
  const first = () => { show(); w.querySelector('.w-static')?.setAttribute('hidden', ''); };
  if (def.heavy) idle(first); else first();
};

// Optional step map: tick the stages you understood; kept in this browser only.
const stepMap = () => {
  const m = document.getElementById('map'), stages = [...document.querySelectorAll('.stage[id^="st"]')];
  if (!m || !stages.length) return;
  const key = `lesson:${location.pathname}`;
  let done = {};
  try { done = JSON.parse(localStorage.getItem(key) || '{}'); } catch { /* storage blocked: start empty */ }
  const sum = m.querySelector('.map-sum'), count = () => { sum.textContent = `${stages.filter((s) => done[s.id]).length} of ${stages.length} stages marked as understood`; };
  for (const s of stages) {
    const title = s.querySelector('h2').textContent;
    const li = document.createElement('li'), l = document.createElement('label'), box = document.createElement('input'), a = document.createElement('a');
    Object.assign(box, { type: 'checkbox', checked: !!done[s.id] });
    box.setAttribute('aria-label', `Understood: ${title}`);
    Object.assign(a, { href: `#${s.id}`, textContent: title });
    box.addEventListener('change', () => {
      done[s.id] = box.checked;
      try { localStorage.setItem(key, JSON.stringify(done)); } catch { /* private window */ }
      count();
    });
    l.append(box); li.append(l, a); m.querySelector('ol').append(li);
  }
  count();
  m.hidden = false;
};

if (typeof document !== 'undefined') {
  for (const w of document.querySelectorAll('.w[data-w]')) {
    const def = widgets[w.dataset.w];
    if (def) build(w, def);
  }
  stepMap();
}
