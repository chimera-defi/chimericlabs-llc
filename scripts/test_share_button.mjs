// Regression for assets/share.js: the copy button needs the clipboard write API and a failed write must stay quiet.
// Run: node scripts/test_share_button.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const source = readFileSync(new URL('../assets/share.js', import.meta.url), 'utf8');

function load(clipboard) {
  const button = {
    hidden: true, dataset: {copy: 'https://chimericlabs.xyz/'}, textContent: 'Copy link', listeners: {},
    addEventListener(type, fn) { this.listeners[type] = fn; },
  };
  const ctx = {
    navigator: {clipboard},
    document: {querySelectorAll: (sel) => (sel === '[data-copy]' ? [button] : [])},
    setTimeout: () => 1,
  };
  vm.createContext(ctx);
  vm.runInContext(source, ctx);
  return button;
}

const rejecting = load({writeText: async () => { throw new Error('NotAllowedError'); }});
assert.equal(rejecting.hidden, false, 'the button shows when clipboard.writeText exists');
await rejecting.listeners.click();
assert.equal(rejecting.textContent, 'Copy link', 'a denied clipboard write does not claim success');

const missing = load({});
assert.equal(missing.hidden, true, 'clipboard without writeText leaves the button hidden');

const working = load({writeText: async () => {}});
assert.equal(working.hidden, false);
await working.listeners.click();
assert.equal(working.textContent, 'Copied');

console.log('share copy button checks writeText and keeps a denied clipboard write quiet');
