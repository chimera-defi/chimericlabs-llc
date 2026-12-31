# Bug hunt retry — chimericlabs-llc (lane/hunt-chimericlabs-llc-t123113-retry-swarm)

Target file (most changes in the last day, `git log --since=1.day --name-only`): `tests/test_edge_cases.py`, 12 commits.

## Satisfying the blocked previous attempt

The previous attempt (lane/hunt-chimericlabs-llc-t123113-swarm) landed the fix and its verification but ended blocked: its report went to `REPORT-hunt-chimericlabs-llc-t123113.md`, not the retry name this brief requires. This retry re-verified the landed fix end to end on this host and commits the report as `REPORT-hunt-chimericlabs-llc-t123113-retry.md`.

## The bug and the landed fix

`scripts/token-usage/transcript_lines.py` `lines()` spawned `subprocess.Popen(['zstd', '-dc'], ...)` unguarded (pre-fix tree of commit `70213454~1`). On a host without the `zstd` binary this raised an uncaught `FileNotFoundError` traceback instead of the module's clean-error contract `RuntimeError('zstd failed on a transcript (exit N)')` asserted by `tests/test_edge_cases.py::DecompressionFailure::test_codex_split_raises_when_zstd_fails_instead_of_returning_empty` (`self.assertIn("zstd failed", str(cm.exception))`, no traceback). Fix: commit `70213454` ("fix(transcript-lines): raise on a missing zstd binary instead of a traceback"), already an ancestor of this branch's HEAD (`73543748`); it wraps the `Popen` in `try/except FileNotFoundError` → `RuntimeError('zstd failed on a transcript (zstd not found)') from None`, leaving the exit-code/corruption path unchanged.

## Reproduced and verified on this host (commands run)

- Pre-fix repro: `git checkout 70213454~1 -- scripts/token-usage/transcript_lines.py`, then `uv run --with pytest python -m pytest "tests/test_edge_cases.py::DecompressionFailure::test_codex_split_raises_when_zstd_fails_instead_of_returning_empty" -p no:cacheprovider` → exit 1, `FileNotFoundError: [Errno 2] No such file or directory: 'zstd'` (subprocess.py:1990 traceback). File restored with `git checkout HEAD -- scripts/token-usage/transcript_lines.py`. The `zstd` binary is absent on this host (`command -v zstd` empty), so the missing-binary condition is the host default; no PATH trick needed here.
- Fixed, narrowest proof: `uv run --with pytest python -m pytest "tests/test_edge_cases.py::DecompressionFailure" "tests/test_edge_cases.py::CodexDays" -q -p no:cacheprovider` → `2 passed`. PASS shows the clean `zstd failed` path with and without the binary present-path cases the class covers; it does NOT cover multi-day sessions or `frame_end`/`has_later_frame` streaming offsets.
- Whole target file: `uv run --with pytest --with pillow python -m pytest tests/test_edge_cases.py -q -p no:cacheprovider` → `46 passed, 4 subtests passed`. Without `--with pillow`, `test_share_check_reports_unreadable_card` fails (`0 != 1`) — host env missing Pillow, not a code bug; with Pillow it passes. This run does NOT cover other test files or non-test modules.

## What I did not run

Full suite never runs on this host per the brief (`boxrun . 'uv run --frozen python -m pytest tests -q -n 8 -p no:cacheprovider'` is box-only); I ran only the named files above. No lint/typecheck command exists for this repo (no pyproject; plain Python scripts) and none was run. Browser end-to-end impossible: `google-chrome` not installed here.

VERDICT: land — one reproduced bug (unguarded `zstd` spawn in `scripts/token-usage/transcript_lines.py` pre-fix crashed hosts without the binary instead of the module's clean `zstd failed` error), already fixed by landed commit `70213454`, re-verified here: pre-fix `uv run --with pytest python -m pytest "tests/test_edge_cases.py::DecompressionFailure::test_codex_split_raises_when_zstd_fails_instead_of_returning_empty" -p no:cacheprovider` → exit 1 `FileNotFoundError: ... 'zstd'`; fixed same command → `1 passed`, plus `DecompressionFailure CodexDays` → `2 passed` and `tests/test_edge_cases.py` with Pillow → `46 passed`; nothing else reproduced and nothing else was changed.
