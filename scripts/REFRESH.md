# Refresh the server-data pages

```bash
scripts/refresh_pages.sh          # everything
scripts/refresh_pages.sh tokens   # token usage, building, lane bench, routers, prices (15 to 45 minutes, by server load)
scripts/refresh_pages.sh map      # agent map, work and replay
python3 scripts/page_dates.py     # data date on each live page
```

Run it on the agent server. It reads the logs, rebuilds the tables and pages, runs the checks, opens a PR, merges it, waits for the deploy and prints the date each live page shows. No model is needed. It runs every night at 00:30 UTC (`token-usage-refresh.timer`); a failed token half does not stop the map half, and the other way round.

## What feeds what

| Page | Data | Written by |
|---|---|---|
| `token-usage/`, `token-usage/data.html` | `token-usage/data.json`, `daily.csv` | `token-usage/refresh.sh` steps 1 to 6 |
| `building/` | `data/commits_*.csv`, `projects.json`, `film_tokens.json`, `token-usage/data.json` | step 4b, step 7, `build_building_page.py` |
| `lane-bench/` | `lane-bench/data.json`, made from the `data/swarm_*.csv` tables (last 7 days) | step 4c, `swarm_runs.py` then `lane_bench_data.py` |
| `routers/`, `inference-prices/`, `meshproof/` | `data/swarm_*.csv`, `data/prices.csv` | steps 4c and 7b, `swarm_runs.py`, `prices.py`, `build_meshproof.py` |
| `agent-swarm-speed/`, provider table only | `data/swarm_daily.csv` | step 4c, then `build_agent_speed_page.py` (the benchmark runs and the settings table are fixed text) |
| `explore/` | the same `data/swarm_*.csv` and `data/prices.csv`, read when the page opens | steps 4c and 7b |
| `agent-swarm-map/` | `agent-swarm-map/data/*.js`; tokens by provider come from `token-usage/daily.csv` | `weekly.sh` in the agent-swarm-map repo; `data/map_usage.py` in every token refresh |

Every data file is described in `research/data/README.md`.

## When it stops

It publishes nothing and prints a line starting `FAIL`, `refusing` or `LEAK`. Fix that cause and run the command again.

| Message | Do this |
|---|---|
| `fell X -> Y with no "restated" changelog entry` | Find out why an old day changed. If the new number is right, add a row dated today to `research/data/changelog.csv` that starts `Restated:` |
| `FAIL FIX…` | A check in the private generator failed: fix `build_v5.py` or its check in the generator folder that `token-usage/refresh.sh` names, and commit there |
| `Long prose (N): …` | A sentence is over 15 words. If it is a changelog row, split it in `research/data/changelog.csv` and land that first |
| `generator has uncommitted edits` | Commit them in that same folder |
| `WARNING … failed` | The run goes on and that page keeps its last numbers; fix the named script |
| nothing printed, exit 1 at once | The nightly run holds the lock; wait for it to end |
