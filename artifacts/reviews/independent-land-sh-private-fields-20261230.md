# Independent review: 59d5507ee9..HEAD (a985897b only)

Asked thing: land.sh must refuse private lane-bench fields carried on the branch. Done: land.sh:82 adds a branch-diff gate
`git diff -U0 --no-color refs/remotes/origin/main...HEAD -- research/lane-bench/data.json | grep -E '^\+.*"(api_key|secret|password|session_text|transcript|prompt|balance|monthly_price|plan_price|quota)"'`
before push/PR/merge, mirroring the pre-existing staged gate at land.sh:72. bash -n clean.

Checks opened: land.sh:82 tested by tests/test_land_sh.py::test_reused_branch_private_lane_bench_field_is_refused (poison committed on a pushed reused branch, so the staged gate is silent; the branch-diff gate must fire). Whole file run: `uv run --frozen python -m pytest tests/test_land_sh.py -q -p no:cacheprovider` -> 8 passed. The new test does NOT cover: fresh-branch path of line 82, other lane-bench files, field-name variants, uppercase keys, scripts-run-before-refusal ordering.

Bug on base shown: same test on base land.sh (59d5507ee9) -> FAILED, land.sh printed "landed https://example.test/pr/1" (carried {"balance":999} landed); new code exits 1 "refusing: private field in lane-bench data" before push.

Grid old vs new (carried-on-reused-branch, committed): exact fields balance/quota allow->REFUSE (intended, answer changed); `"balance_usd"` variant allow->allow (miss: regex needs closing quote right after the field name, both gates), `Balance` uppercase allow->allow (case-sensitive list, both gates), field in research/lane-bench/lane_bench.tsv allow->allow (gate scoped to data.json only, pre-existing scope, unchanged), clean public change allow->allow (no false positive on public keys; PUBLIC_ROW_KEYS disjoint from the list), quoted word in prose {"notes":["quota"]} allow->REFUSE (over-broad: any adjacent-quoted list word in an added line refuses; same regex already at line 72, inherited, not introduced).

No address, host, user or key file name added by the diff; the field list pre-existed at land.sh:72.

Commands run: pytest tests/test_land_sh.py (whole, local); grid harness /tmp/grid2.py old vs new land.sh on 8 cases; bash -n land.sh.
Not run: whole suite via boxrun (no code committed by me; report file only), tests/test_scripts.py (lane-bench page rendering, not land.sh's tool), shellcheck.
VERDICT: land - the asked gate exists, refuses the carried-field reused branch before push, test fails on base showing the landed bug; only inherited over-breadth (quoted word in prose) and pre-existing scope gaps (other lane-bench files, suffixed field names) remain, none introduced by this diff.
