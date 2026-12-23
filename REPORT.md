# Audit: three riskiest modules (money, deletes, parsing) - redo after drop

Reject reason quoted from the brief: "branch lane/audit-chimericlabs-llc-cont-swarm was
dropped (landed:6aae2c6); successor successor ok but has no branch."

## Predecessor check

- `git log main..lane/audit-chimericlabs-llc-cont-swarm` is empty (0 unique commits):
  the branch holds nothing that is not already on `main`.
- The landed fix `6aae2c6` (Merge PR #565, `land/mirror-quoted-attrs-1223`) is in this
  worktree: `scripts/mirror_eth2_articles.py` already skips URL attributes that begin
  inside another attribute's quoted value. Nothing was redone for the mirror.

## Modules read

1. `scripts/safe_write.py` (writes: temp file + chmod + replace + unlink on failure)
2. `scripts/token-usage/commit_sweep.py` (rewrites its row cache, deletes stale cache
   entries, parses `git log --numstat` output)
3. `research/trading-bot-contract/build.py` (money figures and the `<!--need: -->`
   expression parser)

Also read while ranking risk: `scripts/share.py`, `scripts/data/trading_bot_export.py`,
`scripts/token-usage/provider_model_toggle.py`, `scripts/data/export.py`,
`scripts/portfolio_inventory.py`, `scripts/commits_by_project.py`, `scripts/seo.py`,
`scripts/check_data.py`, `scripts/check_wren_jobs.py`, `scripts/token-usage/lane_bench.py`,
`scripts/token-usage/transcript_lines.py`, `scripts/data/commits.py`,
`scripts/data/events.py`, `scripts/data/advisor_scan.py`, `scripts/data/film_tokens.py`.

## What I reproduced

Nothing. I could not reproduce a defect in the three modules, so I changed no code.

Checked and found sound:

- `safe_write.write_bytes` refuses a symlinked parent before creating directories and
  again before writing, replaces (never follows) a symlink at the target, keeps the
  target's mode for regular files and 0644 for symlinks, and unlinks the temp file on
  any failure. `check_input` refuses a symlinked input and a symlinked parent.
- `commit_sweep.sweep_store` keys rows by SHA, deletes cache rows for SHAs no longer
  reachable, merges the landed flag across clones, and writes the cache through
  mkstemp + os.replace with cleanup. Its parser skips records with too few fields.
- `trading-bot-contract/build.py` substitutes only real data paths (keywords and
  string contents stay literal), resolves list indices (`rows.0.all`), and `need()`
  evaluates only literals, boolean/comparison operators. A missing path exits with a
  message. Rebuilding the page from the committed `data.json` + `page.src.html`
  reproduces the committed `index.html` up to the share/SEO post-processing that
  `share.py`/`seo.py` add afterwards.

The single failure in the full stdlib test run is environmental, not a defect:
`tests.test_edge_cases.MoreEdgeCases.test_share_check_reports_unreadable_card` expects
`share.py check` to reject a non-image card, which needs Pillow. Without Pillow
`share.size()` returns None by design; with Pillow the whole suite passes.

## Commands that prove it

    uv run --with Pillow --no-project python3 -m unittest discover -s tests -p "test_*.py"   # 140 tests, OK
    uv run --with Pillow --no-project python3 -m unittest tests.test_security tests.test_scripts   # Ran 51 tests, OK
    uv run --no-project python3 -m unittest tests.test_trading_bot_build -v                 # Ran 1 test, OK
    uv run --no-project python3 scripts/token-usage/test_provider_model_toggle.py           # Ran 4 tests, OK
    node scripts/token-usage/test_provider_model_toggle.mjs                                 # ok
    uv run --no-project python3 -m unittest tests.test_delegate_yield                      # Ran 8 tests, OK
    uv run --no-project python3 scripts/seo.py check                                        # SEO check passed (22 articles)
    uv run --no-project python3 scripts/portfolio_inventory.py --check                     # ok: 39 repos
    uv run --no-project python3 scripts/data/check_data.py                                 # data checks ok
    git rev-list --count main..lane/audit-chimericlabs-llc-cont-swarm                       # 0

## What is left

- The three modules have no reproduced defect; deeper adversarial work on the
  private-data paths (`trading_bot_export.py` needs the private onchain sweep, the
  token CSVs are host-only) could not be exercised here.
- The Pillow dependency of the share card tests is documented above; no code change
  was made for it.
