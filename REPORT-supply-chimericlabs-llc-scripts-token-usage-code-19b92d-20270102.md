REPORT supply-chimericlabs-llc-scripts-token-usage-code-19b92d (codex_daily_split security pass)

What I found
- Existing fix check: commit 906d9846 (refuse malformed handoff rows, csv.Error/ValueError clean exits) and 06febe31 (csv.Error fail-closed) are already ancestors of this branch's HEAD; not redone. AUDIT-rv-supply-snap-c68215d.md's note about codex_daily_split.py:81 catching only (OSError, ValueError) no longer applies: line 87 already catches csv.Error.
- Reproduced defect (input validation): analysis/codex_files.csv row shorter than the header leaves csv.DictReader restval None, and main() line 97 `r['last_ts'][:10]` raised TypeError traceback before any message. Repro before fix: printf 'file,last_ts,last_total,first_total\nshort.jsonl\n' > analysis/codex_files.csv; python3 -I scripts/token-usage/codex_daily_split.py 2026-10-18 -> TypeError 'NoneType' object is not subscriptable at codex_daily_split.py:97, rc=1 with traceback.
- Also covered by the same guard: empty file/last_ts values previously slipped through (empty last_ts produced a bogus '' date row via by_day line 69); now fail closed.
- Permissions surface reviewed: read paths are globbed under ~/.codex and gated by is_inside(h, f) (symlink/hardlink escape refused) in safe_write.check_input for both CSVs; writes go through safe_write.write_text (refuse_symlinked_parent, mode-preserving, atomic replace). No permissions defect reproduced; symlinked ~/.codex root itself is followed by is_inside's resolve, left as is (out of this module's one-defect scope, not reproduced as a defect).
- Not reproduced / not changed: codex_daily_corrected.csv rows with empty date still write an empty-date row (pre-existing, positional None for 'date' unreachable); same-basename file collisions in paths{} pre-existing; no hook/guard/gate added beyond the fail-closed exits the brief's scope allows.

Fix
- commit c0cc82ff on lane/supply-chimericlabs-llc-scripts-token-usage-code-19b92d-20270102-swarm (local only, not pushed): scripts/token-usage/codex_daily_split.py +2 lines, refuse non-empty-string file/last_ts with `codex_daily_split: analysis/codex_files.csv needs non-empty file and last_ts values`, exit 1 clean.

Commands that prove it
- Repro after fix: same short-row CSV -> `codex_daily_split: analysis/codex_files.csv needs non-empty file and last_ts values`, rc=1, no Traceback.
- Happy path end to end: header-only analysis/codex_files.csv + codex_daily_corrected.csv '2026-01-01,1,2' -> `0 sessions` rc=0, both CSVs rewritten with headers and the corrected row intact.
- Tests covering the module: `uv run --frozen python -m unittest tests.test_codex_daily_split_malformed tests.test_edge_cases -v` -> Ran 49 tests, OK (includes CodexDays by_day case, DecompressionFailure parse RuntimeError, oversized-field clean exits). What these do NOT cover: main()'s full ~/.codex glob path (no transcripts on this host) and the None-last_ts guard itself (no test asserts the new message).
- Not run: full suite (boxrun only, per host rules); ruff not installed (`uv run --frozen ruff` fails: no such binary), pyproject has no lint/typecheck target; nothing else to run for a 2-line exit-path change.

Left: nothing blocking; branch local, single commit, no push/merge.
