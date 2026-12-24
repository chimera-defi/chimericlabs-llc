# Token usage page

`index.html`, `data.html` and `data.json` here are generated. Do not hand-edit them.

- `index.html`: the short page. `scripts/token-usage/front_page.py` fills `page.src.html` with numbers from `data.json` and `daily.csv`. It stops when the data no longer supports the lead sentence.
- `data.html`: every chart and table, from the private generator below. Links to old sections and shared charts on `index.html` forward here.

## Refresh

```bash
scripts/token-usage/refresh.sh          # full run, a few minutes
scripts/token-usage/refresh.sh --quick  # reuses the commit table and skips the model and campaign sweeps
```

One command refetches the source data, rebuilds the page, runs the checks and copies the result here.
Then it runs `node scripts/check-tokens.mjs`. Review `git diff --stat` and open a PR. Never push to `main`.

Stages (labels as the script prints them; stage 2, the commit and lines-of-code sweep, was retired 13 Dec):

- **1/6** Tokens: usage audit, Claude session csvs, Codex sessions, ledger, MCP log, storage.
- **3/6** Models by week and the node-operations campaign (full run only).
- **4/6** Codex daily split. Fresh csv and txt files are copied into the generator's `handoff/` folder. The last-7-days files are rebuilt, then `case_studies.py` recomputes the section 9 case studies from DispatchBench rows, local Claude transcripts and the handoff files. It writes `case_studies.json` (numbers and text) and `case_studies.html` (the snippet, rendered from the json), and stops if a recomputed number differs from the benchmark report. DispatchBench lives at `DISPATCHBENCH` (default `~/workspace/dispatchbench/results`).
- **4b** Consolidated daily table: `commit_sweep.py` (one pass over every repo; reused by `--quick` when the table exists), then `build_daily.py` writes `daily.csv` and `monthly.csv` into `handoff/`. Tokens come from the previous `data.json`, so the table is rebuilt from the fresh one before the second build. Both csv files are published here. `delegate_yield.py` also writes the per-lane and per-week delegate-yield fragment for the page and `delegate_yield.csv` here, attributing commits from swarm branch heads, lane branch names and Co-Authored-By trailers, and splitting test-only and formatting-only commits out of quality work.
- **4c** Lane bench: `lane_bench_data.py` reads `telemetry.db` read-only in the swarm folder and atomically rewrites `research/lane-bench/data.json` with public aggregates only. A failure warns and leaves the published file unchanged; it never stops the token page refresh.
- **4d** Events: `events.py` derives the model markers from the raw files into one `events.csv` the chart reads.
- **5/6** `build_v5.py` (private and `--public`), then `fable_callers.py` (weekly; skipped while its output is under 6 days old), then both builds again. The first build writes the MCP totals the traffic step reads; the second embeds its output. Then `check_v5.py` and `public_leak_scan.py`.
- **6/6** Copy the public page here as `data.html`, and its data.
- **6b** Traffic into `data.json`: `fable_callers.py` reads the bus database and Claude/Codex logs read-only and adds `traffic` (bus senders and recipients, who started each Fable run and by what path, Opus 5.5 comparison, coverage dates). Aggregates only; no session names or prompts. About 40 s. One paused consumer is renamed "Another consumer" and its own block is dropped, so its name never ships.
- **6c/6** Copy `daily.csv` and `monthly.csv` here, then run `validate_daily.py` to check the daily table against `data.json` (and `monthly.csv` as the exact sum of its daily rows).
- **6d** `front_page.py` writes `index.html` once `daily.csv` is in place. Before it, `provider_model_toggle.py` adds model chips to the provider chart on `data.html`, using weekly shares from `data.json` and `delegate_yield.csv`. Models without token data are omitted; unknown portions stay unsplit. The refresh reapplies the generator after copying the page.
- **7** Export the token series into `research/data/` with `export.py`, restate commit-count drops, and run `check_data.py --fresh`.
- **8** Tool-error families for the weekly self-improve pass, written outside the repo and never published; a failure does not stop the refresh.

Section 9 (case studies) and the traffic donuts in section 10 are read from `handoff/case_studies.html` and `handoff/section10-snippet.html` at build time.

The cutoff is the current UTC day. The build stops with "Stale daily input" if any daily source ends before it.

## Where the generator lives

`TOKEN_USAGE_SRC` (default `~/claude-usage-audit`) is the generator checkout. It is not part of this repo.

- `dashboard-v3-*`: data acquisition.
- `dashboard-v5-*/build_v5.py`: generates the page.
- `dashboard-v5-*/check_v5.py`: copy, word-budget and data checks.

The public page carries the sibling-page shell (top bar, nav, kicker, footer, meta, canonical), defined in `site_shell.py`. The leak scan exempts those exact strings only. The all-branch commit count in the cross-reference to the building page is the sum of `commits_since_2025-10_total` in `handoff/commits_by_project.csv`.

To change the short page, edit `page.src.html` or `front_page.py` and run it. To change `data.html`, edit `build_v5.py` and the matching `check_v5.py` assertion, then refresh.

## Things to know

- Claude deletes old session transcripts after about 30 days. A fresh export loses the early days, so the sync keeps the larger copy of each day in `claude_daily_dim.csv`. Do not clear `handoff/`.
- Not refreshed by the script, edit by hand when they change: `SOURCES.md`, `OTHER_SOURCES.md`, the notes in `handoff/`, `mac_codexbar.csv` (laptop snapshot) and the cost file.
- Cost data and anything marked internal never reach the public page. `public_leak_scan.py` enforces it.
- Crypto content stays out of this page. Crypto-named projects and senders are grouped or masked in the build.

## Share link

The Tokens Over Time chart has a **Share** button. It copies the `data.html` URL with `#hero?...`, which restores the chart state: range, granularity, metric, cumulative, event markers, measurement, lanes and overlay. Defaults are left out, and an unknown value falls back to the default. The link holds no personal data.
