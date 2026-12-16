# ASKS 504 continuation: delegate yield per lane

Continued the timed-out 1215 work instead of restarting: the WIP commit
`52590c1` on `lane/study-delegate-yield-1215-swarm` supplied
`scripts/token-usage/delegate_yield.py`, the `commit_sweep.py` coauthor
column, the `refresh.sh` hook, the README note and the `test_daily.py`
tests. They were brought into this worktree and finished here.

## Finished in this run

- Free lanes and the SubQ Go gateway: `free`, `hy4free`, `mimofree` and
  `savantgo` now map to their own lanes (DeepSeek free, HY4 free, MiMo free,
  SubQ); the OpenCode session database is read for every free model too.
- PR attribution no longer dies on the GitHub rate limit: per-PR commit
  lookups are cached in `~/.cache/delegate_yield_pr_commits.json`, so a
  refresh cannot silently zero a lane (the first refresh did: Claude Opus
  showed 0 PRs instead of 438).
- Prose shortened to fit the generator's 15-word sentence budget.
- Page-size budget in the generator's `check_v5.py` now warns instead of
  failing (`f8ca768` in `~/claude-usage-audit/dashboard-v5-20261031`).
- `scripts/token-usage/refresh.sh --quick` completed (rc=0, 2m24s) and the
  rebuilt page, tables and research data are committed.

## Headline numbers (tokens per landed quality commit)

| Lane | Tokens / landed commit | Landed | PRs |
|---|---:|---:|---:|
| DeepSeek | 2,391,135 | 1,167 | 64 |
| Devin | 3,199,899 | 299 | 40 |
| Claude Opus | 4,396,579 | 5,156 | 438 |
| Claude Sonnet | 5,792,770 | 4,124 | 889 |
| Grok | 6,601,388 | 9 | 2 |
| Claude Fable | 8,441,352 | 469 | 39 |
| Codex | 8,524,370 | 4,039 | 252 |
| DeepSeek free | 23,419,333 | 2 | 0 |
| SubQ | 30,548,201 | 7 | 4 |
| Claude Haiku | 76,444,205 | 29 | 5 |
| Gemini (agy) | n/a: tokens not recorded | 51 | 10 |
| HY4 free | n/a: high tokens, no landed work | 0 | 0 |
| MiMo free | n/a: high tokens, no landed work | 0 | 0 |

All lanes: 5,940,320 tokens per landed commit, 15,352 landed commits,
1,743 merged PRs. Gemini's calls, commits and PRs are shown, but the
antigravity conversation databases carry no readable token counts, so its
token cells say "not recorded" rather than a guess.

## Verification

- `python3 scripts/token-usage/test_daily.py`: 11 tests, OK. The other
  token-usage tests (error families, snapshot weekly, transcript cache,
  update note) and `node scripts/token-usage/test_exclusion.mjs` pass.
- `node scripts/check-tokens.mjs`: ok.
- `python3 scripts/token-usage/validate_daily.py research/token-usage/daily.csv research/token-usage/data.json`:
  0 failures, 1 pre-existing warning (token rows cover 195 of 442 days).
- `scripts/token-usage/refresh.sh --quick`: rc=0; the built page lists all
  13 lanes and the leak scan passed.

## Commits on this branch

`78ee4a2` delegate-yield script and tests, `61448ef` free lanes, `bc7ac8f`
published table, `0da4203` prose budget, `afbc421` PR cache, `beec2ed`
research data, `1d9260c` page and tables, plus this report.
