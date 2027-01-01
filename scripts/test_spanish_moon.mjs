// Regression: Moon on a String keeps its title in Spanish mode.
// Run: node scripts/test_spanish_moon.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const context = {self: {}};
vm.runInNewContext(readFileSync(new URL('../games/es/fair-Moon.js', import.meta.url), 'utf8'), context);
const {exact} = context.self.ES_DICT;

assert.equal(exact['Moon on a String'], 'Luna en un hilo');
const heading = ['Moon', 'on a', 'String'].map((t) => exact[t] ?? t).join(' ');
assert.equal(heading, 'Luna en un hilo');
for (const [en, es] of Object.entries(exact)) assert.notEqual(en, es, `untranslated entry: ${en}`);
