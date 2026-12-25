# Slop audit, 2026-12-25 (report only, no code change)
Ordered by lines saved then safety. Every grep was run from the repo root over tracked code, tests, workflows, scripts and docs.

1. `scripts/token-usage/lane_bench_data.py:383-402` (plus `import tempfile:19`) — **21 lines**.
   Proof: `write_atomic` is only called here at :446-447; `safe_write.write_text` is the existing atomic helper (same parent-symlink checks, mode, temp+replace) and is already imported by sibling scripts. No test or workflow names `write_atomic`.
   Other side: the `.lane_bench.` temp prefix could be expected by cleanup or tests; grep `lane_bench\.` and `write_atomic` finds none, so it does not hold.

2. `scripts/share.py:128-134` `_file_mode` — **7 lines**.
   Proof: `grep -rn _file_mode` hits only its definition and :146; `safe_write._mode` at :9 is the same function (symlink => 0644, else mode & 0777) and `share.py` already imports `safe_write.refuse_symlinked_parent`.
   Other side: keeping share independent of a private helper; `_mode` is in the same shared module share already imports, and tests exercise both via public writes, so it does not hold.

3. `scripts/seo.py:31,34-38` `Metadata.redirect` parse — **6 lines**.
   Proof: `seo.py` already imports and calls `has_meta_refresh` at :13,:104; the duplicate handler only feeds `meta.redirect` at :123. `grep -rn redirect scripts/seo.py tests scripts/test_seo.py` shows no external reader.
   Other side: avoids a second parse per page; `has_meta_refresh(head)` is a tiny head-only parse on the same string and is already the shared definition, so it does not hold.

4. `scripts/check_orphans.py:63-68` `inside_root` — **6 lines** (net **5** with one aliased import).
   Proof: `grep -rn inside_root` shows the definition plus callers in check_orphans, share, seo, portfolio_inventory; `safe_write.is_inside:67` is identical. `safe_write` is stdlib-only and sits in the same `scripts/` directory imported by share/seo.
   Other side: check_orphans is run as a standalone script; Python puts `scripts/` on `sys.path[0]` when run directly and tests insert `SCRIPTS`, so the local import works and the reason does not hold.

5. `scripts/token-usage/delegate_yield.py:245-249` `lane_of_coauthors` / `model_of_coauthors` — **5 lines**.
   Proof: `grep -rn 'lane_of_coauthors\|model_of_coauthors'` hits only these defs and `scripts/token-usage/test_daily.py` (:412-460); production callers use `attribution_of_coauthors` directly.
   Other side: tests exercise a public convenience API; those assertions can call `attribution_of_coauthors(text)[0/1]`, so the wrapper-only reason does not hold.

6. `scripts/token-usage/provider_model_toggle.py:192-209,389-390` two delegate folds — **5 lines**.
   Proof: both functions are called only once, adjacent, at :389-390; `grep -rn 'read_delegate_'` finds no tests, workflows or other scripts. Both iterate `_delegate_rows(csv_path)` with the same accumulator shape.
   Other side: named functions document total vs weekly shapes; one `read_delegate` returning `(totals, weeks)` keeps both names in the unpacking and saves a second pass, so the reason does not hold.

7. `scripts/token-usage/build_daily.py:177-182` `opencode_db_path` / `devin_db_path` — **4 lines**.
   Proof: only callers are :188-190; `grep -rn 'opencode_db_path\|devin_db_path' tests scripts` finds no tests or other modules. Both are the same `os.environ.get(ENV, expanduser(default))` one-liner.
   Other side: two named helpers read clearly at call sites; a two-line `_db_path(env, default)` keeps the env names at call sites and removes duplicate definitions, so the reason does not hold.

8. `scripts/commits_by_project.py:38,77` `--through` — **1 line**.
   Proof: `grep -rn -- '--through' tests scripts .github docs README.md` only shows this usage/docstring and `scripts/data/commits.py` (a different script run by refresh.sh:62). `commits_by_project.py` is not invoked by refresh/CI with the flag; tests call it with three positional args.
   Other side: a manual way to cut history at a date; no current entry point or doc uses it, and the default `9999-12-31` makes the clause dead on every exercised path, so the reason does not hold.

9. `scripts/token-usage/delegate_yield.py:49` `MODEL_ALIASES = MODEL_ID_LABELS = MODEL_LABELS` — **1 line**.
   Proof: `grep -rn 'MODEL_ALIASES\|MODEL_ID_LABELS' . --exclude-dir=.git` hits only this assignment; tests use `MODEL_LABELS` and `model_of_id`.
   Other side: backward-compatible names for outside importers; no tracked or documented caller exists, so it does not hold.

10. `scripts/build_building_page.py:338` `at_nov3` — **1 line**.
    Proof: `uvx pyflakes scripts` reports `local variable 'at_nov3' is assigned to but never used`; grep finds only this line. `daily` is still used at :339.
    Other side: maybe a future figure; unused in every code path and tests, so it does not hold.

11. `scripts/build_agent_speed_page.py:243` `cmr_low_ok` — **1 line**.
    Proof: `uvx pyflakes scripts` reports it assigned but never used; grep finds only this line. `both_low` is still used at :242 for `change(...)`.
    Other side: would document the low-effort pass count; no reader or build output uses it, so it does not hold.

12. `scripts/token-usage/last7.py:49` `if d in corrected:` — **1 line**.
    Proof: line 48 raises `SystemExit` when `d not in corrected`; line 49 then tests the same membership again. `grep -n corrected scripts/token-usage/last7.py` shows no other writes to the mapping.
    Other side: defensive readability; the condition cannot be false after the raise, so it does not hold.

Total estimated deletion: ~60 lines.
