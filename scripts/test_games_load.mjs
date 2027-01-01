// Regression for games/load.js: retries keep the progress bar ticking and an offline
// copy includes gzipped mesh/wasm files.
// Run: node scripts/test_games_load.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const here = new URL('../', import.meta.url);
const src = fs.readFileSync(new URL('games/load.js', here), 'utf8');
const bytes = (s) => new TextEncoder().encode(s);
const response = (b) => ({
  ok: true, status: 200, body: null,
  arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength),
});

function boot(fetch) {
  const events = {}, appended = [], intervals = new Map();
  const sayEl = {textContent: ''}, barEl = {style: {width: '', setProperty(k, v) { this[k] = v; }}};
  let nextInterval = 1;
  class FakeBlob { constructor(parts, o) { this.parts = parts; this.type = o?.type; } }
  class FakeURL { static createObjectURL() { return 'blob:test'; } static revokeObjectURL() {} }
  const ctx = {
    URL: FakeURL, Blob: FakeBlob, TextDecoder, DataView, Uint8Array, Int32Array, Uint16Array, AbortController,
    atob, btoa, console,
    document: {
      currentScript: {src: new URL('games/load.js', here).href},
      documentElement: {lang: 'en', outerHTML: ''},
      readyState: 'complete',
      getElementById(id) { return id === 'say' ? sayEl : id === 'bar' ? barEl : null; },
      createElement(tag) { return {tag}; },
      body: {append(el) { appended.push(el); el.onload?.(); }},
    },
    fetch,
    addEventListener(type, fn) { (events[type] ??= []).push(fn); },
    setTimeout(fn, ms) { return ms >= 20000 ? 0 : setTimeout(fn, 0); },
    clearTimeout(id) { if (id) clearTimeout(id); },
    setInterval(fn) { const id = nextInterval++; intervals.set(id, fn); return id; },
    clearInterval(id) { intervals.delete(id); },
  };
  ctx.self = ctx;
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return {ctx, gameFiles: ctx.gameFiles, events, appended, intervals, sayEl, barEl};
}

// A drop followed by a tap must restart the progress ticker while files retry.
{
  let fail = true, release, retrySeen;
  const retryStarted = new Promise((r) => { retrySeen = r; });
  const gate = new Promise((r) => { release = r; });
  const app = boot(async (url) => {
    if (url === 'game.js') return response(Uint8Array.of(1));
    if (fail) throw Error('offline');
    retrySeen();
    await gate;
    return response(Uint8Array.of(2));
  });
  const loading = app.gameFiles.start({js: 'game.js', size: 1, need: {'a1b2c3d4e5.webp': 1}, text: 'say', bar: 'bar'});
  for (let i = 0; i < 200 && !app.sayEl.textContent.includes('connection dropped'); i++) await new Promise((r) => setTimeout(r, 5));
  assert.match(app.sayEl.textContent, /connection dropped/);
  assert.equal(app.intervals.size, 0);
  fail = false;
  app.events.pointerdown[0]();
  await retryStarted;
  assert.equal(app.intervals.size, 1, 'progress ticker restarts after tap-to-retry');
  release();
  await loading;
  assert.equal(app.intervals.size, 0);
  assert.equal(app.appended.length, 1);
}

// Saving a game with .mesh.gz/.wasm.gz files embeds them and inline() swaps those paths.
{
  const files = {
    'loader.js': bytes('loader'),
    'game.js': bytes('gameFiles.take("a1b2c3d4e5.mesh.gz");gameFiles.take("f6e5d4c3b2.wasm.gz");'),
    'media/a1b2c3d4e5.mesh.gz': bytes('mesh'),
    'media/f6e5d4c3b2.wasm.gz': bytes('wasm'),
  };
  const app = boot(async (url) => {
    const name = url.endsWith('/games/load.js') ? 'loader.js' : url;
    assert.ok(name in files, url);
    return response(files[name]);
  });
  await app.gameFiles.start({js: 'game.js', size: files['game.js'].length, need: {}});
  const saved = await app.gameFiles.save('');
  const all = JSON.parse(saved.match(/^self\.GAME_FILES=(.*);\n/s)[1]);
  assert.deepEqual(Object.keys(all).sort(), ['a1b2c3d4e5.mesh.gz', 'f6e5d4c3b2.wasm.gz']);
  assert.match(app.gameFiles.inline('media/a1b2c3d4e5.mesh.gz'), /^data:.*;base64,/);
  assert.match(app.gameFiles.inline('../media/f6e5d4c3b2.wasm.gz'), /^data:.*;base64,/);
}

console.log('games/load.js retry progress and gzip save ok');
