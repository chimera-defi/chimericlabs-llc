// Regression for games/es/night-ferry-Undertow.js: the landing feedback keeps Head side / Tail side in Spanish.
// Run: node scripts/test_es_night_ferry_undertow.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

globalThis.self = globalThis;
globalThis.top = globalThis;
globalThis.location = {search: '?lang=es', pathname: '/games/play/night-ferry/games/Undertow.html', hash: ''};
globalThis.sessionStorage = {getItem: () => null, setItem() {}};
globalThis.MutationObserver = class { observe() {} };
globalThis.addEventListener = () => {};
globalThis.setInterval = () => {};
globalThis.document = {
  documentElement: {appendChild() {}}, title: '',
  head: {append() {}}, body: {appendChild() {}},
  createElement: () => ({style: {}, addEventListener() {}, appendChild() {}}),
};
let drawn;
class Ctx {
  fillText(s) { drawn = s; }
  strokeText() {}
  measureText() { return {width: 0}; }
}
globalThis.CanvasRenderingContext2D = Ctx;

vm.runInThisContext(fs.readFileSync('games/es/night-ferry-Undertow.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('games/es.js', 'utf8'));

const tr = s => { new Ctx().fillText(s); return drawn; };
assert.equal(tr('Head side · 3.25 m from centre'), 'Lado de la cabeza · 3.25 m del centro');
assert.equal(tr('Tail side · 2.10 m from centre'), 'Lado de la cola · 2.10 m del centro');
assert.equal(tr('Head side · 0.00 m from centre'), 'Lado de la cabeza · 0.00 m del centro');
assert.equal(tr('3 m from centre'), '3 m del centro');
assert.equal(tr('-3 m from centre'), '-3 m del centro');
assert.equal(tr('12.5 m from centre'), '12.5 m del centro');
