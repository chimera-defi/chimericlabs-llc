# Review f0a176c8ce..e2e301f4541a45d66e0b3f0d044d9221fd24d656

Branch lane/rv-merged-sw-chimericlabs-llc-0f4f7f-swarm; range holds exactly one commit, e2e301f4541a45d66e0b3f0d044d9221fd24d656 `lesson: keep the native details marker on summaries` (Co-Authored-By: DeepSeek V4.1 Flash), parent f0a176c8ce. Files: assets/lesson.css, design-system/components/patterns.css, new scripts/test_lesson_css.mjs, new design-system/scripts/test_patterns.mjs.

## Was the asked thing done? No, end to end.

The commit swaps `.lesson details > summary` from `display:flex;align-items:center;padding:0` to `display:list-item;min-height:44px;padding:9px 0`, which is the right shape (flex drops the disclosure triangle). But the shipped lesson pages research/abc/{claim,pillars,primes}/index.html load assets/disclose.css **after** assets/lesson.css, and assets/disclose.css:4 `details > summary { list-style: none }` plus :11 `::-webkit-details-marker { display: none }` still suppress the native marker; `.lesson details > summary` declares no list-style, so disclose's rule (0,0,2) is the only match and wins that property. Headless Chrome computed style on the real link order (harness replicating claim/index.html): base `display=flex listStyleType=none`; commit `display=list-item listStyleType=none`; control page without disclose.css `listStyleType=disclosure-closed`. So the native triangle is absent before **and** after the commit; the commit's message claim ("Use display:list-item ... to keep the marker") is not delivered on the pages. A control edit adding `list-style: revert` to the lesson rule yields `disclosure-closed` in Chrome, but disclose.css's ::before caret would then double with the triangle, so the full ask needs a disclose.css interaction this commit does not attempt.

Command run on the broken case: `google-chrome --headless=new --disable-gpu --no-sandbox --dump-dom <harness loading tokens.css field-lab.css site.css article.css lesson.css share.css disclose.css in claim order>` -> `display=list-item listStyleType=none` on e2e301f4 (marker still gone).

## Checks cited, opened and what they do not cover

- `node scripts/test_lesson_css.mjs` -> `ok` exit 0. It regex-matches the rule text for `display:\s*list-item` and `min-height:\s*44px`. PASS here does **not** cover rendered marker: it ignores disclose.css's list-style:none/::-webkit-details-marker, Firefox, and open/closed states, so it passes while the page still shows no native triangle.
- `node design-system/scripts/test_patterns.mjs` -> `ok .ds-steps pads counters ... exit 0`. Covers only the patterns.css rule text for `decimal-leading-zero`; not the stale inline copy below.

## New tests on base code (detached worktree at f0a176c8, tests copied in)

- `node scripts/test_lesson_css.mjs` exit 1, AssertionError "summary keeps its disclosure marker", actual rule `display: flex; align-items: center; min-height: 44px; padding: 0; ...` -> bug shown in rule-text sense; the rendered-marker bug on base is shown by the Chrome run above (listStyleType=none on base too).
- `node design-system/scripts/test_patterns.mjs` exit 1 `FAIL .ds-steps pads counters ...` -> base rule `content: "0" counter(step)` fails the check; bug shown.

## The bundled ds-steps change (unasked, second task in one commit)

Old vs new grid for `li::before` counter content: steps 1-9 unchanged (`01`..`09` both, "0"+counter pads to two digits, decimal-leading-zero pads to two digits); steps >=10 changed: old `"0"+10` = `010`..`018` -> new `10`..`18`. Live pages with >9 steps: research/building/index.html ds-steps 18 li and research/claudefolio/index.html 11 li, both link design-system/styles.css which imports patterns.css, so the fix is correct there. Left stale: research/token-usage/data.html:420 inline copy still `content: "0" counter(step)` (no ds-steps markup found in that file, orphaned rule; note only). The counter fix is real but out of the commit's stated task.

## Findings

1. Asked thing not done: native details marker still suppressed on lesson pages by assets/disclose.css:4,:11 (defect left).
2. Unasked added checks: scripts/test_lesson_css.mjs and design-system/scripts/test_patterns.mjs are new gate scripts the brief did not ask for; reported as findings per the brief, left in place (extra tests skipped, not removed).
3. One commit bundles two tasks (lesson marker + ds-steps counter) against keep-one-task-per-PR.
4. Diff adds no address, host, user or key file names; only CSS rules and the two test scripts.

## Tests run whole (no -k), files I could not run

- node scripts/test_lesson_css.mjs ok; node scripts/test_lesson.mjs ok (lesson.js widget kit, untouched by diff but same tool family).
- node design-system/scripts/test_patterns.mjs ok; node design-system/scripts/test_check_contrast.mjs ok; node design-system/scripts/test_check_tokens.mjs ok (all exit 0).
- Could not run: browser-engine rendering beyond headless-Chrome computed styles (no Firefox on host); lab-rig tools/content-diff.mjs not present in this checkout so the content-frozen proof was not run (diff touches CSS and new scripts only, no content files). Full suite not run: no code was committed by this review; targeted files only, per host rule.

VERDICT: fix, one reason: the commit's own claim (native marker kept on lesson summaries) is false on the shipped pages because assets/disclose.css:4 `list-style:none` and :11 still suppress it and the new rule does not counter them, so the asked thing is left undone; commands run: node scripts/test_lesson_css.mjs, node scripts/test_lesson.mjs, node design-system/scripts/test_patterns.mjs, node design-system/scripts/test_check_contrast.mjs, node design-system/scripts/test_check_tokens.mjs, google-chrome --headless=new --disable-gpu --no-sandbox --dump-dom (link-order harness, base and commit, with and without disclose.css).
