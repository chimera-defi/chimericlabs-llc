// node --test scripts/test_es_red_dress.mjs: Red Dress Spanish strings reach the page through es.js.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

test('Red Dress translates its static and dynamic Spanish strings', () => {
  const ctx = { URLSearchParams, location: { search: '?lang=es', pathname: '/games/play/arcade/Red-Dress.html' }, sessionStorage: { getItem: () => null, setItem: () => {} }, document: { documentElement: { lang: '' } }, addEventListener: () => {}, console };
  ctx.self = ctx;
  ctx.top = {};
  ctx.MutationObserver = class { constructor(cb) { ctx.observer = cb; } observe() {} };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('games/es/arcade-Red-Dress.js', 'utf8'), ctx);
  vm.runInContext(fs.readFileSync('games/es.js', 'utf8'), ctx);
  const tr = (s) => { const node = { nodeType: 3, parentNode: { nodeName: 'DIV' }, nodeValue: s }; ctx.observer([{ type: 'characterData', target: node }]); return node.nodeValue; };
  assert.equal(tr('Unknown brick · sample A3   /   18°'), 'Ladrillo desconocido · Ejemplo A3 / 18°');
  assert.equal(tr('Open in a browser with WebAssembly or WebGL 2.'), 'Abre esto en un navegador con WebAssembly o WebGL 2.');
  assert.equal(tr('West pier · A3   /   18°'), 'Muelle oeste · A3 / 18°');
  assert.equal(tr('A3 · 18°   /   0 of 3 lights out'), 'A3 · 18° / 0 de 3 luces apagadas');
});
