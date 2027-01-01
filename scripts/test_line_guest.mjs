// Regression for games/play/homebound/Line/guest.js: a bad ?nightline envelope
// must not kill the guest, and a misshapen passport must not break visit/earn.
// Run: node scripts/test_line_guest.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = fs.readFileSync(new URL('../games/play/homebound/Line/guest.js', import.meta.url), 'utf8');

function boot(envelope) {
  const sent = [];
  const sandbox = {
    URL, URLSearchParams, console,
    location: {search: envelope ? `?nightline=${encodeURIComponent(envelope)}` : '', hash: ''},
    document: {
      currentScript: {dataset: {door: 'homebound'}},
      title: 'Homebound',
      body: {dataset: {}, append() {}},
      head: {append() {}},
      addEventListener() {},
      querySelector: () => null,
      createElement: () => ({dataset: {}}),
    },
    addEventListener() {},
  };
  sandbox.window = sandbox;
  sandbox.parent = {postMessage: (msg) => sent.push(msg)};
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox, {filename: 'guest.js'});
  return {sent, api: sandbox.astraVoyage};
}

const env = (passport) => JSON.stringify({arrival: {route: 'homebound'}, passport});

// Malformed JSON and an array arrival fall back to the start message, no api, no throw.
for (const bad of ['not-json{', JSON.stringify({arrival: [], passport: {visited: [], stamps: []}})]) {
  const {sent, api} = boot(bad);
  assert.equal(api, undefined);
  assert.equal(sent[0].kind, 'start');
  assert.equal(sent[0].id, 'homebound');
}

// Missing/null passport and non-array visited/stamps are coerced so visit/earn work.
for (const passport of [undefined, null, {visited: 'ride/run', stamps: 'fair/tidefold', hands: 'x'}]) {
  const {api} = boot(env(passport));
  assert.equal(api.visit('ride/run'), true);
  assert.equal(api.earn('city/whale'), true);
  assert.deepEqual([...api.passport.visited], ['ride/run']);
  assert.deepEqual([...api.passport.stamps], ['city/whale']);
  assert.equal(api.passport.hands, 0);
}

// A well-formed passport is preserved and still dedupes.
const {api} = boot(env({visited: ['ride/run'], stamps: ['city/whale'], hands: 3}));
assert.equal(api.visit('ride/run'), false);
assert.equal(api.earn('city/whale'), false);
assert.equal(api.passport.hands, 3);

console.log('line guest envelope validation ok');
