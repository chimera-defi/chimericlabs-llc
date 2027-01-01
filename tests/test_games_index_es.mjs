// Regression for games/es/index.js: Spanish mode on games/index.html left the
// Exit Strategy level labels and the share "Copied" confirmation in English.
// Run: node --test tests/test_games_index_es.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const read = p => fs.readFileSync(path.join(root, p), 'utf8');

test('games index Spanish translates level labels and Copied', () => {
  const nodes = ['Ferry Run', 'Series B', 'Demo Day', 'Copied', 'Games'].map(
    value => ({ nodeType: 3, nodeValue: value, parentNode: { nodeName: 'P' } }),
  );
  let onLoad;
  globalThis.self = globalThis;
  globalThis.top = {};
  globalThis.location = { search: '?lang=es' };
  globalThis.sessionStorage = { getItem: () => null, setItem() {} };
  globalThis.innerWidth = 390;
  globalThis.innerHeight = 844;
  globalThis.requestAnimationFrame = () => {};
  globalThis.addEventListener = (type, fn) => { if (type === 'load') onLoad = fn; };
  globalThis.MutationObserver = class { observe() {} };
  globalThis.document = {
    title: 'Games — ChimericLabs',
    head: { append() {} },
    documentElement: { nodeType: 1, nodeName: 'HTML', lang: 'en', childNodes: nodes, getAttribute: () => null },
    body: { appendChild() {} },
    head: { append() {} },
    createElement: () => ({
      style: {}, setAttribute() {}, remove() {},
      getContext: () => ({ clearRect() {}, beginPath() {}, arc() {}, fill() {} }),
    }),
  };

  new Function(read('games/es/index.js'))();
  new Function(read('games/es.js'))();
  onLoad();

  assert.deepEqual(nodes.map(n => n.nodeValue), [
    'Ruta del ferry', 'Serie B', 'Día de demostración', 'Copiado', 'Juegos',
  ]);
});
