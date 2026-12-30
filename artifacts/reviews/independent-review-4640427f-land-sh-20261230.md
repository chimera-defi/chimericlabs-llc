# Independent review: 4640427f40..HEAD (branch lane/rv-fx-supply-chimericlabs-llc-scripts-token-usage-land-sh-20261230-swarm, HEAD 05d1ff83)

Asked thing: land.sh must refuse private lane-bench fields carried on the branch. Done:
the branch-diff gate at scripts/token-usage/land.sh:82 scans added lines of
research/lane-bench/data.json before push/PR/merge, mirroring the staged gate at line 72
(both now require a quoted JSON key + colon, case-insensitive, suffix-tolerant).

Checks opened: tests/test_land_sh.py::test_reused_branch_private_lane_bench_field_is_refused
poisons a pushed reused branch (staged gate silent, so the branch gate must fire);
variants test covers balance_usd and Balance; fresh-branch test covers the staged gate;
quoted-prose test covers the regression fixed in 05d1ff83. Whole test file run:
`uv run --frozen python -m pytest tests/test_land_sh.py -q -p no:cacheprovider` -> 11 passed, 2 subtests passed.
It does NOT cover: other lane-bench files (lane_bench.tsv), non-data.json paths, removals
(only added lines checked), arbitrary nested/prose false positives beyond the one case.

Broken case on base: copied base 4640427f40 land.sh + new tests to /tmp/rvbase-test and ran
pytest on tests/test_land_sh.py -> 4 failed, 9 passed; reused/fresh branch poison
'{"balance":999}' / '{"balance_usd":999}' / '{"Balance":999}' printed "landed https://example.test/pr/1"
on base, refused on HEAD (exit 1, no push). Bug shown; not drop.

Grid old (4640427f40) vs new (HEAD) regexes, added-line samples:
- "balance": 999, "quota": 5, "api_key": "x", {"balance": 1}: allow->REFUSE (intended, both gates)
- "balance_usd": 999, "Balance": 999, "monthly_price_usd": 20, "my_balance_field": 3,
  "prompt_note": "ok": allow->REFUSE (new catches case/suffix variants; my_balance_field/prompt_note
  are intentionally conservative substring matches inside quoted JSON keys)
- "notes": ["quota"], "public_field": "balance", checkbox: "balance", "provider": "balance":
  REFUSE->allow (old matched quoted field words anywhere on the line; new requires key colon)
- "totally_public": 1, "cost_basis": "used": allow->allow (unchanged, no false positive on existing public keys)
Note: old had no branch gate at all; reused-branch cases allow->REFUSE with the new gate.

No address, host, user or key file name added to code by the diff (field-name list pre-existed at line 72).

Commands run: `uv run --frozen python -m pytest tests/test_land_sh.py -q -p no:cacheprovider`
(local, whole file -> 11 passed); base-code run of the same file in /tmp/rvbase-test -> 4 failed;
`bash -n scripts/token-usage/land.sh` -> clean; `git diff 4640427f40..HEAD --check` -> clean;
regex old/new grid in Python on 17 added-line cases.
Not run: shellcheck; whole repo suite via boxrun (no code committed by me; report file only);
tests/test_scripts.py (not land.sh's tool).
VERDICT: land - branch gate and hardened staged gate match the ask, new tests fail on base showing the landed leak, no introduced defect.
