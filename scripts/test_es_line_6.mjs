// Regression: Line 6 translates the page heading in Spanish mode.
// Run: node scripts/test_es_line_6.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const context = {self: {}};
vm.runInNewContext(readFileSync(new URL('../games/es/line-6.js', import.meta.url), 'utf8'), context);
const {exact} = context.self.ES_DICT;
const page = readFileSync(new URL('../games/play/line-6/index.html', import.meta.url), 'utf8');
const heading = page.match(/<h1[^>]*>([^<]+)<\/h1>/)[1];

assert.equal(heading, 'The 6:03 to the Pacific');
assert.equal(exact[heading], 'El 6:03 al Pacífico');
assert.notEqual(exact[heading], heading);

console.log('ok');
