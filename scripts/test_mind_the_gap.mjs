// Regression for games/play/arcade/Mind-the-Gap.html: the canvas setup rejects bad pixel ratios and dimensions and no-ops without a 2d context.
// Run: node scripts/test_mind_the_gap.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const html = readFileSync(new URL('../games/play/arcade/Mind-the-Gap.html', import.meta.url), 'utf8');
const game = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)]
  .map((match) => match[1])
  .find((text) => text.includes('function pe('));
const core = game.slice(0, game.indexOf('var E=t=>document.getElementById'));

function context() {
  const result = () => ({data: new Uint8ClampedArray(160 * 160 * 4), addColorStop() {}});
  result.addColorStop = () => {};
  return new Proxy({}, {
    get: () => result,
    set: () => true,
  });
}

function boot({width = 400, height = 800, dpr = 1, hasContext = true} = {}) {
  const ctx = {
    window: {devicePixelRatio: dpr, addEventListener() {}},
    innerWidth: width,
    innerHeight: height,
    document: {
      querySelector: () => ({style: {}}),
      createElement: () => ({width: 0, height: 0, getContext: () => (hasContext ? context() : null)}),
    },
  };
  vm.createContext(ctx);
  vm.runInContext(core + '\nthis.__pe=pe;})();', ctx);
  const canvas = {width: 0, height: 0, getContext: () => (hasContext ? context() : null)};
  return {view: ctx.__pe(canvas), canvas};
}

const missing = boot({hasContext: false});
assert.doesNotThrow(() => missing.view.draw({}, 0), 'no 2d context leaves draw a no-op');
assert.equal(missing.view.worldX(100), 248, 'no 2d context keeps pointer mapping finite');

const negative = boot({dpr: -1});
assert.equal(negative.canvas.width, 400, 'negative devicePixelRatio falls back to 1');
assert.equal(negative.canvas.height, 800);

const empty = boot({width: 0});
assert.equal(empty.canvas.width, 0, 'zero viewport leaves the canvas size alone');
assert.doesNotThrow(() => empty.view.draw({}, 0));

const huge = boot({height: Infinity});
assert.equal(huge.canvas.height, 0, 'non-finite viewport leaves the canvas size alone');
assert.doesNotThrow(() => huge.view.draw({}, 0));

for (const [width, height] of [[0.1, 800], [400, 0.1], [1, 1e308]]) {
  const tiny = boot({width, height});
  assert.equal(tiny.canvas.width, 0, 'sub-pixel viewport leaves the canvas size alone');
  assert.ok(Number.isFinite(tiny.view.worldX(100)), 'sub-pixel viewport keeps pointer mapping finite');
  assert.doesNotThrow(() => tiny.view.draw({}, 0));
}

console.log('Mind the Gap canvas setup guards bad ratios, sizes and a missing 2d context');
