# Security pass: games/play/arcade/Mind-the-Gap.html (input validation)

## Found and fixed

`pe()` guarded viewport values only with finite and positive checks (`innerWidth`/`innerHeight`), then sized the canvas with `Math.round`. Valid positive but sub-pixel viewports (e.g. width or height 0.1) still passed that guard, rounded to a 0-pixel canvas, made the scale `o = 0`, and `view.worldX()` returned `NaN`/`-Infinity`. Pointer input then fed `NaN` into the drag target (`Ot` -> `j(t, 86, 392)`) and corrupted the game state; `draw` also called `setTransform` with a zero scale. A very tall positive viewport was capped only by `1600/innerWidth`, not height, so `H` could be non-finite/absurd (e.g. `1e308` with width 1).

Reproduced before the fix with the module's own `pe` core in Node:
`{width: 0.1, height: 800}` gave canvas `0x800` and `worldX(100) === NaN`;
`{width: 400, height: 0.1}` gave canvas `400x0` and `worldX(100) === -Infinity`;
`{width: 1, height: 1e308}` gave canvas height `1e308`.

Fix (ad361884):
- Cap `i` by `1600/innerHeight` as well as `1600/innerWidth`, matching the existing max-canvas-width intent.
- Reject the reflected size unless `W` and `H` are finite and at least 1 before creating/attaching the canvas, so `f` stays unset and `worldX` keeps its finite fallback.

No permission defects (inert/hidden controls, file picker triggering, hash/file validation) reproduced; validation in `oe`, `Ct`, `ce`, `fe`, `Xt` and `Vt` already checks prototype/keys/types/ranges and rejects bad hash/file input through the existing catch paths.

## Commit

- `ad361884` — Mind the Gap: reject zero-size canvases and cap tall viewports

## Verification

- Ran: `node scripts/test_mind_the_gap.mjs` -> pass, exit 0 (added assertions for sub-pixel width/height and tall viewport: canvas left at 0x0, `worldX` finite, `draw` no-op).
- What that test does NOT cover: real browser canvas IDL clamping, actual pointer/drag end-to-end rendering, `Understudy` hash round-trip, and non-canvas validation paths (`fe`/`Ct`/`Vt`) beyond loading the module core.
- Did not run: the full Python/Node suites or `boxrun` (host rule; no other files changed).

## Left

- Nothing else in this module. `Understudy` reel-length bound (pull values near 950 ms and above produce a hash longer than its `o <= 250` check) is a caller consistency note, not changed per the module-only brief.
