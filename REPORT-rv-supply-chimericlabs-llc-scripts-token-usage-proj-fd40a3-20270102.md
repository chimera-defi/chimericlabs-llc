# Review: 22cf8d16..621b3b53 (project_donut count guard)

Asked thing: refuse `commits_all_refs` that are not whole non-negative ints instead of rendering silently. Done: `scripts/token-usage/project_donut.py` loops `pj['projects']` before `build_groups`, raises `ValueError` on `type(v) is not int or v < 0`; `__main__` already catches `ValueError` → `project_donut: ValueError: ...`, exit 1, no traceback (verified stderr clean).

## Bug claim on base (22cf8d16), broken case
Sandbox copy of base with `projects[0].commits_all_refs = 35013.5`:
`python3 -I scripts/token-usage/project_donut.py out.html` → **exit 0**, total text `70.1K.5`, legend ` .5 · 49.9%` — exactly the claimed silent garbage. Negative `-5`, float `35.0`/`35013.0` (`70.1K.0`), `true` also render exit 0 silently. So the bug is real on base; commit added no tests, so nothing to re-run on base.

## Old vs new on the same grid (projects[0] mutated, command above; new = 621b3b53)
| case | base | new |
|---|---|---|
| 35013 int | exit 0 render | exit 0 render (unchanged) |
| 35013.5 | exit 0 `70.1K.5`, legend `.5 · 49.9%` | exit 1 ValueError refuse |
| -5 | exit 0 silent | exit 1 ValueError refuse |
| 35.0 / 35013.0 | exit 0 `35.2K.0` / `70.1K.0` | exit 1 ValueError refuse |
| true | exit 0 silent (True counted as 1) | exit 1 ValueError refuse |
| "35013" str | exit 1 TypeError refuse | exit 1 ValueError refuse (message only) |
| null | exit 1 TypeError refuse | exit 1 ValueError refuse |
| missing key | exit 1 KeyError refuse | exit 1 KeyError refuse |
| 10**400 | exit 1 OverflowError refuse | exit 1 OverflowError refuse (existing test case) |

Every case whose answer changed (fractional, negative, float, bool) was a silent exit-0 garbage render on base → refuse now; all already-refused cases keep refusing exit 1 with a cleaner message. No case that rendered correctly before now refuses: plain ints pass `type(v) is int`. The guard is exactly what the brief asked; no hook/guard/lint beyond it, no address/host/user/key file names added.

## Tests run (whole files, no -k)
`uv run --frozen python -m unittest tests.test_edge_cases tests.test_token_front_page tests.test_scripts -v` → **Ran 88 tests, OK**. PASSes that prove the change: `test_project_donut_reports_overflowing_count_without_traceback` (overflow still refused exit 1, no Traceback — does NOT cover fractional/negative/bool counts), `test_commits_by_project_donut_is_on_the_front_page` + `test_donut_aria_label_keeps_the_exact_total` (front page inlines the guarded block with real int data, exit 0 — does NOT cover bad counts). Also ran real-data baseline: new tool exit 0 on unmodified projects.json.

Not run: whole suite via boxrun (no code committed, only this report); lint/typecheck not applicable to a .md-only commit. Nothing could not be run.
