// node --test scripts/test_es_a_light_for_you_rehearsal.mjs: the rehearsal game translates Undertow and its labels.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

test('A Light for You rehearsal translates Undertow and the rope/film labels', () => {
  const ctx = {
    URLSearchParams,
    location: { search: '?lang=es', pathname: '/games/play/a-light-for-you-rehearsal/index.html' },
    sessionStorage: { getItem: () => null, setItem: () => {} },
    document: { documentElement: { lang: '' } },
    addEventListener: () => {},
    console,
  };
  ctx.self = ctx;
  ctx.top = {};
  ctx.MutationObserver = class { constructor(cb) { ctx.observer = cb; } observe() {} };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('games/es/a-light-for-you-rehearsal.js', 'utf8'), ctx);
  vm.runInContext(fs.readFileSync('games/es.js', 'utf8'), ctx);
  const tr = (s) => {
    const node = { nodeType: 3, parentNode: { nodeName: 'DIV' }, nodeValue: s };
    ctx.observer([{ type: 'characterData', target: node }]);
    return node.nodeValue;
  };
  assert.equal(tr('Undertow'), 'Resaca');
  assert.equal(tr('2   Undertow'), '2 Resaca');
  assert.equal(tr('1 goes to Fetch. 2 goes to Undertow.'), '1 va a Fetch. 2 va a Resaca.');
  assert.equal(tr('Aligned ·'), 'Alineada ·');
});
