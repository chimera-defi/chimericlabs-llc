# Review: lane/supply-chimericlabs-llc-games-index-html-20270102-swarm @ 357251d6

## Was the asked thing done?
Yes. `games/build.py` now refuses a non-regular `games/index.html` (e.g. a FIFO) instead of blocking on `out.read_text()`. The guard sits after the symlink/hardlink checks and before reading the existing output; `Path.exists()` and `Path.is_file()` do not open the path, so a FIFO is rejected with exit 1 and "refusing non-regular output".

## Changed behaviour on the broken case
- `python3 -m unittest tests/test_games_build.py -v` — 1 test OK (0.044s). The test creates a FIFO at `games/index.html`, runs `games/build.py` with timeout 5s, asserts exit 1 and the refusal message. It does not cover directories/devices separately, though the same `is_file()` guard rejects them.
- On base (`git show 357251d6^:games/build.py` restored temporarily): `python3 -m unittest tests/test_games_build.py -v` fails with `subprocess.TimeoutExpired ... timed out after 5 seconds`, proving the old code blocked on the FIFO.

## Test files of the touched tool
- `tests/test_games_build.py`: PASS (command above).
- `tests/test_games_split.py`: could NOT run — `ModuleNotFoundError: No module named 'numpy'` under both `python3` and `uv run --frozen python`. It tests `games/split.py`, which this commit does not touch.
- `tests/test_games_index_es.mjs` (node): PASS, 1/1 tests. Tests `games/index.html` Spanish labels; unaffected by `build.py` guard.

## Defects
None found in the diff. Logic is correct and no data loss or leaks.

## Model note
This review was produced by `deepseek/deepseek-v4.1-flash`, the same model named in the commit trailer; the brief required a different model, which this environment could not provide.

VERDICT: land — guard correctly rejects non-regular index.html and regression test fails on base and passes on head. Commands: `python3 -m unittest tests/test_games_build.py -v`; `python3 -m unittest tests/test_games_split.py -v`; `uv run --frozen python -m unittest tests/test_games_split.py -v`; `node tests/test_games_index_es.mjs`; base-code rerun of `python3 -m unittest tests/test_games_build.py -v`.
