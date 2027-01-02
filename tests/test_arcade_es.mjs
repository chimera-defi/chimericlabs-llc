import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const source = fs.readFileSync(path.join(root, 'games/es/arcade.js'), 'utf8');

function click(base, origin, protocol, href) {
  const handlers = [];
  globalThis.self = {};
  globalThis.document = {
    addEventListener: (type, handler) => handlers.push(handler),
    documentElement: { lang: 'es' },
    head: { append() {} },
    createElement: () => ({}),
  };
  globalThis.addEventListener = () => {};
  globalThis.location = { origin, protocol };
  new Function(source)();
  const target = new URL(href, base);
  let current = target.href;
  const anchor = {
    get href() { return current; },
    set href(value) { current = String(value); },
    origin: target.origin,
    closest: () => anchor,
  };
  handlers[0]({ target: { closest: () => anchor } });
  return anchor.href;
}

test('arcade es adds lang to same-origin target=_blank links', () => {
  assert.equal(
    click('https://chimeraclabs.xyz/games/play/arcade/index.html', 'https://chimeraclabs.xyz', 'https:', 'Travel.html'),
    'https://chimeraclabs.xyz/games/play/arcade/Travel.html?lang=es',
  );
  assert.equal(
    click('file:///tmp/arcade/index.html', 'null', 'file:', 'Travel.html'),
    'file:///tmp/arcade/Travel.html?lang=es',
  );
});

test('arcade es translates the brick return heading', () => {
  globalThis.self = {};
  globalThis.addEventListener = () => {};
  globalThis.document = {
    addEventListener: () => {},
    head: { append() {} },
    createElement: () => ({}),
  };
  new Function(fs.readFileSync(path.join(root, 'games/es/arcade.js'), 'utf8'))();
  const page = fs.readFileSync(path.join(root, 'games/play/arcade/index.html'), 'utf8');
  const heading = page.match(/<h2 id="stampTitle">([\s\S]*?)<\/h2>/)[1];
  const parts = heading.replace(/<[^>]+>/g, '\n').split('\n').map(s => s.trim()).filter(Boolean);
  assert.deepEqual(parts, ['Back at', 'the', 'pier.']);
  assert.equal(parts.map(part => globalThis.self.ES_DICT.exact[part]).join(' '), 'De vuelta en el muelle.');
});

test('arcade es leaves opaque-scheme links untouched on file pages', () => {
  assert.equal(
    click('file:///tmp/arcade/index.html', 'null', 'file:', 'javascript:alert(1)'),
    'javascript:alert(1)',
  );
  assert.equal(
    click('file:///tmp/arcade/index.html', 'null', 'file:', 'data:text/html,<b>x</b>'),
    'data:text/html,<b>x</b>',
  );
});
