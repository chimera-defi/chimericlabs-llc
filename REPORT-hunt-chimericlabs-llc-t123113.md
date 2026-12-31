# Bug hunt — chimericlabs-llc (lane/hunt-chimericlabs-llc-t123113-swarm)

Target file (most changes in the last day, `git log --since=1.day --name-only`): `tests/test_edge_cases.py`, 12 commits.

## What I found and reproduced

`scripts/token-usage/transcript_lines.py:107` (`lines()`) spawned `subprocess.Popen(['zstd', '-dc'], ...)` unguarded. On a host without the `zstd` binary this raised an uncaught `FileNotFoundError` (traceback) instead of the module's clean-error contract `RuntimeError('zstd failed on a transcript (exit N)')` that `tests/test_edge_cases.py::DecompressionFailure::test_codex_split_raises_when_zstd_fails_instead_of_returning_empty` asserts (`self.assertIn("zstd failed", str(cm.exception))`, no traceback).

Reproduced before the fix: with no `zstd` on PATH,
`uv run --with pytest python -m pytest tests/test_edge_cases.py -q -p no:cacheprovider`
→ `FAILED tests/test_edge_cases.py::DecompressionFailure::test_codex_split_raises_when_zstd_fails_instead_of_returning_empty` with `FileNotFoundError: [Errno 2] No such file or directory: 'zstd'` (44 passed, 2 failed; the other failure, `test_share_check_reports_unreadable_card`, was missing Pillow on this host and passes once Pillow is present — host env, not a code bug).

## Fix

Commit `4e17de41` on `lane/hunt-chimericlabs-llc-t123113-swarm` ("fix(transcript-lines): raise on a missing zstd binary instead of a traceback", Co-Authored-By: INTELLECT-4-free): wrap the `Popen` in `try/except FileNotFoundError` and raise `RuntimeError('zstd failed on a transcript (zstd not found)') from None`; the `with proc:` block and the existing exit-code/corruption checks are unchanged, so a present-but-failing `zstd` still takes the old path.

## Proof (commands run)

- With the binary hidden (`mv /usr/bin/zstd /usr/bin/zstd.hidden`, restored after):
  `uv run --with pytest python -m pytest "tests/test_edge_cases.py::DecompressionFailure" -q -p no:cacheprovider` → `1 passed`.
  This PASS shows the clean RuntimeError path; it does NOT cover a present-but-corrupt `zstd` stream.
- With `zstd` restored:
  `uv run --with pytest python -m pytest "tests/test_edge_cases.py::DecompressionFailure" "tests/test_edge_cases.py::CodexDays" -q -p no:cacheprovider` → `2 passed`.
  This PASS shows the old corrupt-archive path still raises `zstd failed`; it does NOT cover other transcripts or the streaming offset logic (`frame_end`, `has_later_frame`).
- Touched-module neighbours: `uv run --with pytest python -m pytest scripts/token-usage/test_error_families.py scripts/token-usage/test_fable_callers.py -q -p no:cacheprovider` → `21 passed` (they build real zstd payloads and expect `zstd failed`); these do NOT cover `codex_daily_split.parse` on multi-day sessions.
- `node --check` on the extracted game bundle is clean, but I found no reproducible bug in `games/play/exit-strategy/index.html` on this host and changed nothing there.

## What I did not run

Full suite (`boxrun . 'uv run --frozen python -m pytest tests -q -n 8 -p no:cacheprovider'`) never runs on this host per the brief; I ran only the named files above. No lint/typecheck command exists for this repo (no pyproject; Python scripts) and none was run. Browser end-to-end for the game was impossible: `google-chrome` is not installed on this host. `pytest`, `Pillow` and the `zstd` binary were missing locally; I installed `zstd` via apt and ran tests through `uv run --with pytest --with pillow` to separate host-env failures from code bugs — the only code bug that reproduced is the one fixed above.
