# Token usage page: Grok log, Benchmark, Router, Task runs

Checked 2026-12-01 against `research/token-usage/nonadditive_daily.json` (through 2026-12-01).

## What happened
The four chips are disabled checkboxes by design. `data.json` `nonadditive[]` holds one lifetime total per source, and `build_v5.py` (around line 1323) never wrote daily rows, so the chart had nothing to toggle. Nothing was deleted. The source CSVs exist and the acquisition `refresh.sh` already regenerates them through `non_codex_audit_v2.py`.

## Recovered
`scripts/token-usage/nonadditive_daily.py` turns the four handoff CSVs into `research/token-usage/nonadditive_daily.json` (schema `nonadditive-daily-v1`, row `[date, requests, input, cached, output]`, input includes cached). It runs in `refresh.sh` and fails if a series does not reconcile with `data.json` `nonadditive[]`. Cutoff is today's data; coverage is below.

| Series | Days | Range | Source |
|---|---|---|---|
| Grok log | 6 | 2026-11-16 .. 2026-12-01 | `~/.grok/logs/unified.jsonl` |
| Benchmark | 12 | 2026-10-22 .. 2026-11-26 | `~/workspace/dispatchbench/results/*.jsonl` |
| Router | 48 | 2026-05-24 .. 2026-10-28 | `artifacts/*-delegate/events.jsonl` |
| Task runs | 20 | 2026-10-26 .. 2026-11-25 | `agent-host-chat-control/state/state.sqlite` `task_runs` |

## Unrecoverable
- Grok before 2026-11-16: the log has token events (`shell.turn.inference_done`, 622 so far) and the series now follows each refresh to the current day; earlier days are not in the log. The 250 `~/.grok/sessions` folders carry no token counts. Grok traffic of 10-26..10-28 still shows up as 217 `cli=grok` rows in the Benchmark series.
- Router after 2026-10-28: the series ends there (Kimi retired 10-25, last Devin events 10-28). Wrapper-estimated tokens only.
- Task runs and Benchmark end at their last logged day (11-25 and 11-26); they extend only when dispatch or the bench writes new rows.

## Capture next
- Grok: copy the daily `inference_done` counts out of `unified.jsonl` into an append-only csv at each refresh, as `ledger_update.py` does for Claude. The log rotates, so skipping a day loses it.
- Task runs: confirm with the server owner whether dispatch writes `task_runs` after 11-25. Until it does, the series ends there.
- Router: nothing to capture until a delegate wrapper logs again.
