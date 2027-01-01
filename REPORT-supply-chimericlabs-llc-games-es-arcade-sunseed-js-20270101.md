# REPORT — bug hunt games/es/arcade-Sunseed.js

Found one reproducible translation defect and fixed it; commit `3da3e51ed9a9a39899789dd90871e61cc5279bcf` on branch `lane/supply-chimericlabs-llc-games-es-arcade-sunseed-js-20270101-swarm` (local only, no merge/push).

## The defect
`games/es/arcade-Sunseed.js:30` translated "Roll Pip home. Bright grooves pull harder." as `"Lleva a Pip a casa. Lo brillante jala más."` — singular subject and singular verb for plural English "grooves … pull". This hint is on screen in Spanish mode from the start (Sunseed.html controls(), line 501 last branch: valid light, not dark, not rolling, no tea). Fixed to `"Lleva a Pip a casa. Los brillantes jalan más fuerte."` (plural agreement; "más fuerte" keeps the comparative, matching the module's own "Pull harder" → "Jala más fuerte" at line 27).

## How it reproduces (before the fix)
Loaded the real consumer `games/es.js` in node with stubbed browser globals, required `games/es/arcade-Sunseed.js` first exactly as `games/play/arcade/Sunseed.html:3` does, then called the patched `fillText`:
- before: `fillText('Roll Pip home. Bright grooves pull harder.')` rendered `"Lleva a Pip a casa. Lo brillante jala más."`
- after: renders `"Lleva a Pip a casa. Los brillantes jalan más fuerte."`

Same harness checked the other on-screen strings still render correctly ("Stuck in the icing!" → "¡Atascado!", "2 rolls. Pip saved you a slice." → "2 tiros. Pip te guardó un pedazo.", "Try a longer pull." → "Jala más fuerte.").

## Commands that prove it
- `node --check games/es/arcade-Sunseed.js` — dict still parses.
- node harness above (real `games/es.js` engine + real dict, patched-CanvasRenderingContext2D.fillText capture) — before/after render of the fixed string; this is the exact code path the page uses (`C.prototype.fillText` patch in games/es.js:29).
- `google-chrome --headless=new --disable-gpu --dump-dom "http://127.0.0.1:8931/games/play/arcade/Sunseed.html?lang=es"` (python3 -m http.server from repo root) — page loads, `lang="es"`, static nodes translated (`Lleva a Pip a cenar →`, `Ventana nueva`, translated canvas aria-label); no console breakage from the edit.

## Tests
No test in `tests/` references `games/es/arcade-Sunseed.js`, `ES_DICT` or `games/es` (grepped `tests/`; also repo-wide outside `games/es/` only `games/es.js` itself mentions ES_DICT). So there is no test command that covers this module; verification is the end-to-end engine harness above. Full suites were not run on this host per the brief.

## Not run / left
- Did not automate pointer play to reach the end panels headlessly (no Playwright in the environment; screenshots taken but no OCR to read canvas text) — panel compositions were verified string-by-string through the same engine instead.
- Left unfixed, judged deliberate or out of module scope: nav link text `Arcade` leaks English in Spanish mode but does so on every arcade page (repo-wide brand), `<title>Sunseed` is the game name; exact entry `". Pip saved you a slice.": ". Pip te guardó una rebanada."` (games/es/arcade-Sunseed.js:31) is dead (the string is always drawn prefixed by the score, which the patterns at lines 36–49 cover with "pedazo", matching the sequel arcade-One-Seed.js); "Stuck in the icing!" → "¡Atascado!" drops the location but keeps the panel width at 33px Georgia (sibling commit d6f5209e shortened long buttons).
- No other module touched; one commit, one file changed.
