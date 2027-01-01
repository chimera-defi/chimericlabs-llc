// Regression for games/es/night-ferry-The-Pileup.js: the wake button label keeps its dropdown arrow in Spanish.
// Run: node scripts/test_es_night_ferry_pileup.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

globalThis.self = globalThis;
globalThis.top = {};
globalThis.location = {search: '?lang=es', pathname: '/games/play/night-ferry/games/The-Pileup.html', hash: ''};
globalThis.sessionStorage = {getItem: () => null, setItem() {}};
globalThis.MutationObserver = class { observe() {} };
globalThis.addEventListener = () => {};
globalThis.document = {
  documentElement: {}, title: '',
  head: {append() {}}, body: {appendChild() {}},
  createElement: () => ({style: {}}),
};
let drawn;
class Ctx {
  fillText(s) { drawn = s; }
  strokeText() {}
  measureText() { return {width: 0}; }
}
globalThis.CanvasRenderingContext2D = Ctx;

vm.runInThisContext(fs.readFileSync('games/es/night-ferry-The-Pileup.js', 'utf8'));
vm.runInThisContext(fs.readFileSync('games/es.js', 'utf8'));

const tr = s => { new Ctx().fillText(s); return drawn; };
assert.equal(tr('Peak 12 mm ▾'), 'Pico 12 mm ▾');
assert.equal(tr('Still water ▾'), 'Agua quieta ▾');
assert.equal(tr('Peak 12 mm'), 'Pico 12 mm');
assert.equal(tr('Still water'), 'Agua quieta');
