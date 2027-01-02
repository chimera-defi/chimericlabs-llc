// Regression: landlord's heading and title translate in Spanish mode.
// Run: node scripts/test_es_landlord.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

test('landlord translates its heading and title', () => {
  let load;
  const ctx = {
    URLSearchParams,
    location: { search: '?lang=es', pathname: '/games/play/landlord/index.html' },
    sessionStorage: { getItem: () => null, setItem() {} },
    document: {
      title: 'The landlord · A city in one sheet',
      documentElement: { lang: '' },
      body: { appendChild() {} },
      createElement: () => ({
        style: {}, setAttribute() {}, remove() {},
        getContext: () => ({ clearRect() {}, beginPath() {}, arc() {}, fill() {} }),
      }),
    },
    innerWidth: 390, innerHeight: 844, performance, requestAnimationFrame: () => {},
    addEventListener: (type, fn) => { if (type === 'load') load = fn; },
  };
  ctx.self = ctx;
  ctx.top = {};
  ctx.MutationObserver = class { constructor(cb) { ctx.observer = cb; } observe() {} };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('games/es/landlord.js', 'utf8'), ctx);
  vm.runInContext(fs.readFileSync('games/es.js', 'utf8'), ctx);
  const node = { nodeType: 3, parentNode: { nodeName: 'H1' }, nodeValue: 'The landlord' };
  ctx.observer([{ type: 'characterData', target: node }]);
  assert.equal(node.nodeValue, 'El casero');
  load();
  assert.equal(ctx.document.title, 'El casero · Una ciudad en una hoja');
});
