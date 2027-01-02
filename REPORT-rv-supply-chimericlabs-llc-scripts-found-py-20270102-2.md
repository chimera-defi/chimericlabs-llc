# Review: 63c1ad8f31b6ecd3f46fc99e66d7dd75cad1fc72

Branch: lane/supply-chimericlabs-llc-scripts-found-py-20270102-swarm
Asked thing done: yes. `found.py` now finds the real `</head>` after skipping `</head>` text inside script, style and comment regions, and splices inserted tags there instead of inside those regions.

PASS claims:
- `python3 -m unittest tests/test_scripts.py tests/test_security.py -q` -> 84 tests OK. Covers found.py apply/dataset/audit/security paths; does not cover `</head>` literal inside script/style/comment (no new test added).
- Broken-case repair: `python3 /tmp/repro_found.py` on new code put canonical/ld-json/RSS links before the real `</head>` and after the script/style/comment in all three cases.
- Bug shown on base: `python3 /tmp/repro_found_base.py` (base `found.py`) spliced tags inside the script, style and comment at the embedded `</head>`.

Notes: commit adds no address, host, user or key file. Main has no alternative fix; merge does not revert other work.
Not run: full suite via boxrun (`boxrun` not available); no code changed, report only.

VERDICT: land — correct targeted fix, tests pass and base bug reproduced; ran `python3 -m unittest tests/test_scripts.py tests/test_security.py -q`, `/tmp/repro_found.py`, `/tmp/repro_found_base.py`.
