// Regression for assets/lesson.js widgets: typing a multi-digit number must not be rewritten mid-typing.
// Run: node scripts/test_lesson.mjs
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';

class El {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.listeners = {}; this.dataset = {}; this.textContent = ''; this.innerHTML = ''; this.className = ''; }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(type, fn) { (this.listeners[type] ??= []).push(fn); }
  dispatch(type) { for (const fn of this.listeners[type] ?? []) fn({preventDefault() {}}); }
  querySelector(sel) { return sel === '.w-static' ? this.static : null; }
}

const widget = new El('div');
widget.dataset.w = 'factor';
widget.static = new El('div');
const document = {
  createElement: (tag) => new El(tag),
  querySelectorAll: (sel) => (sel === '.w[data-w]' ? [widget] : []),
  getElementById: () => null,
};
globalThis.document = document;
const source = readFileSync(new URL('../assets/lesson.js', import.meta.url), 'utf8');
await import('data:text/javascript,' + encodeURIComponent(source));

const walk = (node, fn) => { if (node instanceof El) { fn(node); for (const child of node.children) walk(child, fn); } };
const find = (pred) => { let hit; walk(widget, (n) => { if (!hit && pred(n)) hit = n; }); return hit; };
const input = find((n) => n.tag === 'input');
const out = find((n) => n.className === 'w-out');
assert(input && out, 'widget built its inputs and output');
assert.equal(widget.static.attrs.hidden, '', 'built widget hides the static example');
assert.match(out.innerHTML, /60 = 2 &times; 2 &times; 3 &times; 5/, 'initial example renders');

input.value = '1';
input.dispatch('input');
assert.equal(input.value, '1', 'typing does not rewrite the field to the minimum');
input.value = '12';
input.dispatch('input');
assert.equal(input.value, '12', 'second digit is appended to the user input');
assert.match(out.innerHTML, /12 = 2 &times; 2 &times; 3/, 'output uses the typed number');

input.value = '';
input.dispatch('input');
assert.equal(input.value, '', 'clearing the field stays empty while typing');
input.dispatch('change');
assert.equal(String(input.value), '2', 'leaving an empty field clamps to the minimum');
input.value = '9999999';
input.dispatch('input');
assert.equal(input.value, '9999999', 'out-of-range number is not truncated mid-typing');
input.dispatch('change');
assert.equal(String(input.value), '999999', 'out-of-range number is clamped on change');
assert.match(out.innerHTML, /999,999 = 3/, 'clamped value is what gets rendered');

console.log('ok');
