# Review: trainpr-chimericlabs-llc-17 (811aeb24cb..dce55a7e4c)

Asked thing done? Yes, all four fixes are present and verified on the broken cases. No report files remain in the diff (eddc9111 dropped two unrequested job reports); note only. No addresses, hosts, users or key files added.

- update_note.py: changelog window `>= cut` -> `> cut` with cut=d1-10 gives 10 days inclusive, not 11. New test `test_changelog_drops_after_ten_days` fails on base (Old event included), passes on head. Test does not cover sections other than gaps or d1<changelog dates.
- refresh_pages.sh: refuses symlinked SRC and WEEKLY path components. New test `test_refuses_symlinked_checkout_before_running_land_sh` fails on base (exit 0, land.sh ran), passes on head. Does not cover symlinked WEEKLY/map branch or symlinked $HOME.
- transcript_lines.py: catches FileNotFoundError from Popen and raises the module's RuntimeError. With PATH lacking zstd, base raised FileNotFoundError, head raises `RuntimeError: zstd failed on a transcript (zstd not found)`. No new test added; existing test_error_families zstd tests could not run (zstd binary absent on host).
- build_building_page.py: catches ZeroDivisionError in main. With before_ai months=0, base printed traceback, head prints `build_building_page: division by zero` and exits 1. Existing test_building_page_reports_oversized_csv_field still passes; no dedicated ZeroDivision test.

Commands run: python3 -m unittest scripts/token-usage/test_update_note.py (8 ok); python3 -m unittest tests/test_refresh_pages.py (1 ok); cd scripts/token-usage && python3 -m unittest test_update_note.py test_error_families.py test_transcript_cache.py test_fable_callers.py (31 run, 4 errors all from missing zstd in test setup); python3 -m unittest tests/test_scripts.py tests/test_coverage.py tests/test_edge_cases.py tests/test_refresh_pages.py (111 run, 1 unrelated edge-case failure, 2 errors missing PIL); base-vs-head checks above. Not run: full suite via boxrun, zstd-dependent test_error_families cases, PIL-dependent share card tests.
VERDICT: land — all four diffs are correct minimal fixes verified on base vs head; only environment-missing unrelated tests.
