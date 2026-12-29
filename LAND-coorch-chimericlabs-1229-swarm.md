# co-orch-1229 drain: land-check report (offline prep run)

Run box: /tmp/job-land-coorch-chimericlabs-1229-18f5d2e9a109b5a3, branch lane/land-coorch-chimericlabs-1229-swarm.
This box's git copy is thrown away and has no remotes and no authenticated gh, so no PR can be opened or merged here and a merge made here never reaches the host. Per run rules: prepared branches only, no merge into main/master, nothing reported as landed-by-me.

## lane/hunt-chimericlabs-llc-20261229-swarm
- Already on main in this checkout: branch tip f413235b65ccb47f9125dd6a6bd6c0ccc04ace34 is byte-identical to main tip f413235 ("Merge pull request #845 from chimera-defi/lane/supply-chimericlabs-llc-scripts-build-building-page-py-20261229-swarm"); main..branch is empty.
- Verdict: already landed upstream via PR #845 merge (merge sha f413235). Nothing to land from this branch here; host main should already contain it - confirm before drain.

## lane/bugs-cont-fixes-1229-swarm
- 14 commits ahead of main (c7feae5..f728ccd incl. merged PRs #849-#853): fixes for events export, advisor_scan/codex_daily_split malformed JSON, whale-cloud pose/controls, breakout feed/security gates, check_page_inventory.
- Diff reviewed (stat: 14 files, +223/-24, scripts + demos + tests only; no page-content words touched).
- Checks run locally on the branch: `uv run --frozen python -m pytest tests/test_advisor_scan_malformed.py tests/test_codex_daily_split_malformed.py tests/test_events_empty.py -q -p no:cacheprovider` -> 4 passed; `tests/test_page_inventory.py` -> 8 passed + 2 subtests; `node scripts/test_whale_pose.mjs` -> whale pose ok; `node scripts/test_breakout_feed.mjs` -> clamps refused unpriceable amount (no errors).
- NOT run: full pytest suite (host rule: only via boxrun on a box), content-diff.mjs, live-page screenshots.
- Verdict: ready; needs a host-side visible merge (gh pr merge --merge) of its open owner PR - cannot be opened/merged from this offline box.

## lane/rv-rv-part-scripts-swarm
- Branch absent from this checkout (git for-each-ref: only bugs-cont-fixes, hunt, land-coorch, rv2-supply, main); its -train lane/rv-part-scripts-train is also absent; no remotes to fetch from; no network/gh auth to reach its open owner PR.
- Digest co-orch-1226.md line 5 lists it READY (owner PR from lane/rv-part-scripts-train).
- Verdict: needs a person - branch/PR unreachable from this run; land it on the host where the remote exists.

## lane/rv2-supply-chimericlabs-llc-scripts-token-usage-refresh-sh-20261228-r2-swarm
- 3 commits ahead of main (4611526, 30f63bf, e4b5fa8): refresh.sh refuses symlinked generator output dirs/files and lane-bench dir before newline stripping; tests/test_scripts.py +37; REVIEW-token-usage-refresh.md record.
- Diff reviewed; security-shaped checks look right (readlink -f comparisons, [ ! -L ] guards, error+exit 1).
- Checks run locally on the branch: `uv run --frozen python -m pytest tests/test_scripts.py -q -p no:cacheprovider` -> 15 passed + 2 subtests.
- NOT run: full pytest suite, shellcheck on refresh.sh (not installed/checked), the refresh itself (needs live token data).
- Verdict: ready; needs a host-side visible merge (gh pr merge --merge) of its open owner PR.

## Summary
hunt: already on main (f413235, PR #845) - landed upstream, confirm on host. bugs-cont-fixes and rv2-supply: prepared + targeted tests green locally; landing blocked offline (no remotes/gh auth; merges here never reach host) -> host must do the visible merges tonight's drain. rv-rv-part-scripts-swarm: branch unreachable in this checkout -> needs a person on the host.
