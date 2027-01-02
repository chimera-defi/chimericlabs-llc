// Regression for assets/breakout.js: a live-feed tick near the goal must report only the amount the raise took.
// Run: node scripts/test_breakout_feed.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const listeners = new Map(), created = [];
class El {
  constructor(tag) {
    created.push(this);
    this.tag = tag; this.children = []; this.attrs = {}; this.dataset = {}; this.listeners = {};
    this.classList = {add: (c) => { this.className = `${this.className} ${c}`.trim(); }};
    this.style = {setProperty() {}};
    this.textContent = ''; this.value = ''; this.hidden = false; this.disabled = false; this.selectedIndex = 0;
  }
  append(...nodes) { for (const n of nodes) this.children.push(n); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(type, fn) { (this.listeners[type] ??= []).push(fn); }
  click() { for (const fn of this.listeners.click ?? []) fn({preventDefault() {}}); }
  focus() { this.focused = true; }
  all() { return [this, ...this.children.flatMap(c => c instanceof El ? c.all() : [])]; }
}
const byId = new Map();
const ids = ['token-list','inv-amount','inv-readout','inv-cta','inv-done','inv-title','inv-terms','inv-scenarios','inv-holding','feed','feed-toggle','listed','listed-title','listed-body','listed-reset','form-token','form-market','goal','share','consequence','m-milestone','m-source','studio-tabs','studio-list','studio-ctx','studio-refs','studio-prompt','refs-label','sugs-label','studio-norefs','studio-status','studio-ask','market-list','mkt-amount','mkt-readout','mkt-title','mkt-question','mkt-yes','mkt-no','mkt-cta','mkt-done','mkt-position','mkt-sell'];
for (const id of ids) { const node = new El('div'); node.id = id; byId.set(id, node); }
byId.get('inv-amount').value = '1000'; byId.get('goal').value = '100000'; byId.get('share').value = '15';
const modes = ['token', 'market'].map((m) => { const b = new El('button'); b.dataset.mode = m; return b; });
const submits = ['token', 'market'].map((m) => { const b = new El('button'); b.dataset.submit = m; return b; });
const addInv = ['100', '1000'].map((v) => { const b = new El('button'); b.dataset.addInv = v; return b; });
const addMkt = ['10', '50'].map((v) => { const b = new El('button'); b.dataset.addMkt = v; return b; });
const root = new El('body');
const document = {
  hidden: false, activeElement: null,
  createElement: (tag) => new El(tag),
  querySelector(sel) {
    if (sel.startsWith('#')) return byId.get(sel.slice(1)) ?? null;
    for (const node of created) if (node.attrs['data-focus'] === sel.slice(sel.indexOf('"') + 1, -2)) return node;
    return null;
  },
  querySelectorAll(sel) {
    return {'[data-add-inv]': addInv, '[data-mode]': modes, '[data-submit]': submits, '[data-add-mkt]': addMkt}[sel] ?? [];
  },
  addEventListener(type, fn) { (listeners.get(type) ?? listeners.set(type, []).get(type)).push(fn); },
};
let observer, tick, running = false, motionChange;
const ctx = {
  document, console, Math: Object.create(Math), Date,
  matchMedia: () => ({matches: false, addEventListener(type, fn) { motionChange = fn; }}),
  IntersectionObserver: class { constructor(fn) { this.fn = fn; observer = this; } observe() {} },
  setInterval: (fn) => { tick = fn; running = true; return 1; }, clearInterval() { running = false; }, setTimeout() {},
  addEventListener() {},
};
ctx.Math.random = () => 0.5;
vm.createContext(ctx);
vm.runInContext(readFileSync(new URL('../assets/breakout.js', import.meta.url), 'utf8'), ctx);
observer.fn([{isIntersecting: true}]);
assert.ok(tick && running, 'ticker started');

const find = (pred) => created.find(pred);
find((n) => n.attrs['data-focus'] === 'tok-ns').click();
byId.get('inv-amount').value = '37900';
byId.get('inv-cta').click();
assert.match(byId.get('token-list').all().map(n => n.textContent).join(' | '), /\$250K of \$250K/);

const seq = [0.3, 0.9965, 0.1];
ctx.Math.random = () => seq.shift() ?? 0.1;
tick();
const list = byId.get('token-list').all();
const meta = list.filter(n => n.textContent.includes('of $250K')).map(n => n.textContent);
const flash = list.find(n => /^\+\$/.test(n.textContent))?.textContent;
const feed = byId.get('feed').all().map(n => n.textContent).join(' | ');
console.log({meta, flash, feed});
assert.equal(flash, '+$100');
assert.match(feed, /\$100 ·/);

// Creator inputs are user-typed: a negative or non-finite goal/share must not print a negative fee or Infinity.
const fire = (node, type) => { for (const fn of node.listeners[type] ?? []) fn({preventDefault() {}}); };
byId.get('goal').value = '-1000';
fire(byId.get('goal'), 'input');
assert.doesNotMatch(byId.get('consequence').textContent, /-\$|Infinity/);
byId.get('goal').value = '1e999';
fire(byId.get('goal'), 'input');
assert.doesNotMatch(byId.get('consequence').textContent, /Infinity|NaN/);
byId.get('share').value = '-5';
fire(byId.get('share'), 'input');
assert.match(byId.get('consequence').textContent, /get 0% of net/);
console.log('creator consequence clamps bad goal/share');

// A caller-set amount past what the pool's price can price must not print Infinity shares or a ∞ payout, and must not trade.
byId.get('mkt-amount').value = '1e308';
fire(byId.get('mkt-amount'), 'input');
assert.doesNotMatch(byId.get('mkt-readout').all().map((n) => n.textContent).join(' '), /Infinity|∞/);
assert.equal(byId.get('mkt-cta').textContent, 'Simulate Yes · $0');
assert.match(byId.get('mkt-readout').all().map((n) => n.textContent).join(' '), /To artist \(1%\) \$0\.00/);
byId.get('mkt-cta').click();
assert.equal(byId.get('mkt-position').textContent, 'None');
assert.equal(byId.get('mkt-done').hidden, true);
console.log('market calculator refuses an unpriceable amount');

// A manual pause must survive a prefers-reduced-motion change event instead of silently restarting the ticker.
byId.get('feed-toggle').click();
assert.equal(running, false, 'manual pause stops the ticker');
motionChange({matches: false});
assert.equal(running, false, 'motion query change leaves a manual pause alone');
console.log('manual pause survives a motion preference change');
