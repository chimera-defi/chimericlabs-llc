# Fix REPORT for fx-merged-sw-chimericlabs-llc-0f4f7f

Worktree merged `lane/merged-sw-chimericlabs-llc-0f4f7f-swarm`, `lane/rv-merged-sw-chimericlabs-llc-0f4f7f-swarm` and `main` (already up to date). Review report is `REPORT-rv-merged-sw-chimericlabs-llc-0f4f7f.md`.

Fix commit: `e83bdcbc lesson: restore the native summary marker over disclose.css`.

## Findings fixed

1. Native details marker still suppressed on lesson pages (report finding 1). `assets/lesson.css` now adds `list-style: revert` to `.lesson details > summary`, restores `.lesson details > summary::-webkit-details-marker { display: revert }`, and disables disclose.css's duplicate custom caret with `.lesson details > summary::before { content: none; display: none }` (higher specificity than disclose.css's `details > summary::before`, so link order does not matter). `research/abc/{claim,pillars,primes}/index.html` load lesson.css then disclose.css; the lesson rules win on specificity.
2. Unasked test/gate scripts and bundled second task (report findings 2 and 3). Reverted the unasked `design-system/components/patterns.css` ds-steps counter change back to its pre-commit rule and deleted `design-system/scripts/test_patterns.mjs`, so the branch now carries only the lesson-marker task and the one test file for it (`scripts/test_lesson_css.mjs`, extended to assert the lesson/disclose interaction: list-style revert, marker pseudo restore, caret content none).
3. Finding 4 (no address/host/user/key names added) still holds; nothing added.

## Tests run

- `node scripts/test_lesson_css.mjs` -> `ok`. It regex-matches the lesson.css rule text (display, list-style revert, 44px, marker restore, caret none); it does NOT render in a browser and does not parse the disclose.css cascade, so render verification is still a manual/Chrome check.
- `node scripts/test_lesson.mjs` -> `ok` (lesson.js widget typing/clamping; untouched by this commit).
- `node design-system/scripts/test_check_tokens.mjs` -> all ok; `node design-system/scripts/test_check_contrast.mjs` -> ok (design-system scripts around the reverted file).

## Not run

- No headless Chrome/Chromium available on this host (`command -v google-chrome/chromium/chromium-browser` empty), so the real link-order rendered-style harness from the review could not be rerun; the CSS fix targets the exact rules cited by the review (`assets/disclose.css:4,:11` and `::before`) with higher specificity and is covered by the rule-level test.
- Full test suite not run per host rule; only the touched/nearby test files were run.
