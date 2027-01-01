#!/usr/bin/env bash
# One command: refetch the source data, rebuild the token-usage page, check it, copy it into this repo.
# usage: scripts/token-usage/refresh.sh [--quick]
#   --quick  reuse the model and campaign sweeps and the commit table from the last full run; token data is always refetched
# env: TOKEN_USAGE_SRC  working folder (default ~/claude-usage-audit): sweeps, ledgers, handoff data and the generator (a local git repo) live there
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="${TOKEN_USAGE_SRC:-$HOME/claude-usage-audit}"
ACQ="$SRC/dashboard-v3-20261031"      # acquisition tree: refresh.sh, sweeps, ledgers
PAGE="$SRC/dashboard-v5-20261031"     # generator: build_v5.py, check_v5.py, handoff/ (sole input), public/ (output)
QUICK=0; [ "${1:-}" = "--quick" ] && QUICK=1
for d in "$ACQ" "$PAGE"; do [ -d "$d" ] || { echo "missing $d (set TOKEN_USAGE_SRC)"; exit 1; }; done
SRCR="$(readlink -f "$SRC")"
[ ! -L "$ACQ" ] && [ "$(readlink -f "$ACQ")" = "$SRCR/dashboard-v3-20261031" ] || { echo "refusing acquisition dir outside TOKEN_USAGE_SRC: $ACQ" >&2; exit 1; }
[ ! -L "$PAGE" ] && [ "$(readlink -f "$PAGE")" = "$SRCR/dashboard-v5-20261031" ] || { echo "refusing generator dir outside TOKEN_USAGE_SRC: $PAGE" >&2; exit 1; }
hd="$PAGE/handoff"
[ ! -L "$hd" ] || { echo "refusing symlinked handoff dir: $hd" >&2; exit 1; }
pub="$PAGE/public"
[ ! -L "$pub" ] || { echo "refusing symlinked public dir: $pub" >&2; exit 1; }
for f in "$pub/index.html" "$pub/data.json"; do
  [ ! -L "$f" ] || { echo "refusing symlinked generator output: $f" >&2; exit 1; }
  [ ! -f "$f" ] || [ "$(stat -c %h "$f")" -eq 1 ] || { echo "refusing hardlinked generator output: $f" >&2; exit 1; }
done
for d in research/token-usage research/data research/lane-bench; do
  if [ -e "$REPO/$d" ] || [ -L "$REPO/$d" ]; then
    [ ! -L "$REPO/$d" ] && [ "$(readlink -f "$REPO/$d")" = "$(readlink -f "$REPO")/$d" ] || { echo "refusing symlinked repo dir: $REPO/$d" >&2; exit 1; }
  fi
done
old_data() {  # write the live data.json to handoff/ via a fresh temp file, so a symlink there is replaced, not followed
  local tmp; tmp=$(mktemp "$PAGE/handoff/.old_data.XXXXXX") || return 1
  if git -C "$REPO" show refs/remotes/origin/main:research/token-usage/data.json > "$tmp"; then
    mv -fT "$tmp" "$PAGE/handoff/.old_data.json"
  else
    rm -f "$tmp"; return 1
  fi
}
# The generator is a local git repo in $PAGE (kept out of this public repo: its redaction rules name withheld projects). Build only committed code, and say which.
git -C "$PAGE" diff --quiet HEAD -- build_v5.py check_v5.py public_leak_scan.py site_shell.py codex_daily.py || { echo "generator has uncommitted edits: commit them in $PAGE first"; exit 1; }
echo "generator commit: $(git -C "$PAGE" rev-parse --short HEAD)"

echo "== $(date +%T) 1/6 tokens: usage-audit, Claude csvs, Codex sessions, ledger, MCP, storage"
( cd "$ACQ" && TOKEN_REPO="$REPO" ./refresh.sh )
# The Grok log rotates, so fold each refresh's inference_done days into a persistent ledger: the data_refresh
# copy would otherwise lose days between runs. The ledger sorts after the freshly generated copy in sync_handoff.
if [ -f "$HOME/.grok/logs/unified.jsonl" ]; then
  python3 -I "$REPO/scripts/token-usage/grok_daily.py" "$HOME/.grok/logs/unified.jsonl" "$ACQ/ledger/grok_requests_daily.csv" \
    || echo "WARN: Grok capture failed; the refresh continues with the ledger as it was" >&2
fi
if [ "$QUICK" = 0 ]; then
  # the old commit_sweep/commit_scope/loc_sweep passes (11 min) are retired: the page reads only the unified table of step 4b (docs/commit-and-token-series.md)
  echo "== $(date +%T) 3/6 models by week, eth2 campaign"
  ( cd "$ACQ" && python3 -I models/model_weekly.py && python3 -I eth2/eth2_campaign.py )
else
  echo "== $(date +%T) 3/6 skipped (--quick)"
fi
echo "== $(date +%T) 4/6 Codex daily split, then copy datasets into handoff/ and rebuild the last-7-days files"
( cd "$ACQ" && python3 -I "$REPO/scripts/token-usage/codex_daily_split.py" 2026-10-18 )   # repo copy of analysis/codex_daily_split.py, with the per-file cache
python3 -I "$REPO/scripts/token-usage/sync_handoff.py" "$ACQ" "$PAGE/handoff"
( cd "$ACQ" && python3 -I headline_refresh.py "$PAGE/handoff" )
python3 -I "$REPO/scripts/token-usage/snapshot_weekly.py" --csv "$REPO/research/data/weekly_limit.csv" --sync-from "${WEEKLY_LIMIT_STATE:-$HOME/.local/state/chimericlabs-llc/weekly_limit.csv}"
cp --remove-destination "$REPO/research/data/weekly_limit.csv" "$PAGE/handoff/weekly_limit.csv"   # the page draws it
python3 -I "$REPO/scripts/token-usage/last7.py" "$PAGE/handoff"
python3 -I "$REPO/scripts/token-usage/case_studies.py" "$PAGE/handoff"   # section 9 snippet + data, from the same cutoff
cp --remove-destination "$REPO/research/token-usage/case_studies.html" "$PAGE/handoff/case_studies.html"   # the script writes into the repo; the build reads handoff/
echo "== $(date +%T) 4b consolidated daily table: one commit sweep, then rows for every UTC day (tokens from the last published data.json until the first build below refreshes them)"
if [ "$QUICK" = 0 ] || [ ! -f "$ACQ/commits/commits_unified.csv" ]; then
  python3 -I "$REPO/scripts/token-usage/commit_sweep.py" "$ACQ/commits/commits_unified.csv"
fi
python3 -I "$REPO/scripts/data/commits.py" "$ACQ/commits/commits_unified.csv" "$REPO/research/data" --through "$(cut -c1-10 "$ACQ/data_through.txt")"   # building page's series, same sweep
python3 -I "$REPO/scripts/token-usage/project_donut.py" "$PAGE/handoff/project_donut.html"   # the building page's donut, same data file
DAILY_THROUGH="$(date -u +%F)" python3 -I "$REPO/scripts/token-usage/build_daily.py" "$ACQ/commits/commits_unified.csv" "$REPO/research/token-usage/data.json" "$PAGE/handoff/daily.csv"
# the swarm tables first: delegate yield, lane bench and the routers page all read them
python3 -I "$REPO/scripts/data/swarm_runs.py" || echo "WARNING swarm_runs.py failed; keeping the published swarm tables"
python3 -I "$REPO/scripts/token-usage/delegate_yield.py" "$PAGE/handoff/delegate_yield.html" "$PAGE/handoff/delegate_yield.json" "$REPO/research/token-usage/delegate_yield.csv" "$ACQ/commits/commits_unified.csv" "$PAGE/handoff" "$REPO"
echo "== $(date +%T) 4c lane-bench: rebuild research/lane-bench/data.json from swarm telemetry"
python3 -I "$REPO/scripts/token-usage/lane_bench_data.py" --out "$REPO/research/lane-bench/data.json" || echo "WARNING lane_bench_data.py failed; keeping published lane-bench data.json"
old_data   # the note says what changed since the page now live
python3 -I "$REPO/scripts/token-usage/update_note.py" "$PAGE/handoff/.old_data.json" "$PAGE/public/data.json" "$PAGE/handoff/daily.csv" "$REPO/research/data/weekly_limit.csv" "$PAGE/handoff/update_note.json" "$REPO/research/data/changelog.csv" "$PAGE/handoff/claude_daily_dim.csv"
rm -f "$PAGE/handoff/.old_data.json"
echo "== $(date +%T) 4d events: derived model markers from the raw files, one events file the chart reads"
python3 -I "$REPO/scripts/data/events.py" "$PAGE/handoff"
cp --remove-destination "$REPO/research/data/events.csv" "$PAGE/handoff/events.csv"
echo "== $(date +%T) 5/6 build twice (traffic needs the first build's MCP totals), verify, leak scan"
( cd "$PAGE" && python3 -I build_v5.py && python3 -I build_v5.py --public )
# tokens in the daily table must come from this build's data.json, so build the table again and rebuild
python3 -I "$REPO/scripts/token-usage/build_daily.py" "$ACQ/commits/commits_unified.csv" "$PAGE/public/data.json" "$PAGE/handoff/daily.csv"
python3 -I "$REPO/scripts/token-usage/lane_bench.py" /home/agents/.sessions/launcher-ledger/swarm/LANE_BENCH.tsv "$REPO/research/token-usage/delegate_yield.csv" "$PAGE/handoff/daily.csv" "$PAGE/handoff/lane_bench.html" || echo "WARNING lane_bench.py failed; page unaffected"
# the note at step 4b compared against the previous build's data; redo it now that this build's data.json and daily table exist
old_data
python3 -I "$REPO/scripts/token-usage/update_note.py" "$PAGE/handoff/.old_data.json" "$PAGE/public/data.json" "$PAGE/handoff/daily.csv" "$REPO/research/data/weekly_limit.csv" "$PAGE/handoff/update_note.json" "$REPO/research/data/changelog.csv" "$PAGE/handoff/claude_daily_dim.csv"
rm -f "$PAGE/handoff/.old_data.json"
# section 10: who talks to Fable and how (bus + transcripts); the second build reads these two handoff files
# the transcript scan runs weekly (#393): skipped while fable_callers.json is under 6 days old (its mtime is the scan's end, so -7 drifts to 8 days); step 6b merges it into data.json every run
if [ -n "$(find "$PAGE/handoff/fable_callers.json" -mtime -6 2>/dev/null)" ]; then
  echo "fable_callers.json is under 6 days old: scan skipped (weekly)"
else
  python3 -I "$REPO/scripts/token-usage/fable_callers.py" "$PAGE/handoff/fable_callers.json" --mcp-data "$PAGE/data.json" --snippet "$PAGE/handoff/section10-snippet.html"
fi
( cd "$PAGE" && python3 -I build_v5.py && python3 -I build_v5.py --public && python3 -I check_v5.py && python3 -I public_leak_scan.py )
echo "== $(date +%T) 6/6 copy into repo and run the repo's own check"
cp --remove-destination "$PAGE/public/index.html" "$REPO/research/token-usage/data.html"   # every chart and table; front_page.py below writes the short index.html
python3 -I "$REPO/scripts/share.py" apply "$REPO" >/dev/null   # the generator page has no share tags or bar; Deploy Pages fails without them
cp --remove-destination "$PAGE/public/data.json" "$REPO/research/token-usage/data.json"
echo "== $(date +%T) 6b traffic block into data.json (paused consumer masked: its name never ships), snippet copy"
python3 -I "$REPO/scripts/token-usage/fable_callers.py" "$PAGE/handoff/fable_callers.json" --reuse --merge "$REPO/research/token-usage/data.json" --snippet "$REPO/research/token-usage/section10-snippet.html"
python3 -I - "$REPO/research/token-usage/data.json" "$REPO/research/token-usage/section10-snippet.html" <<'PY'
import json, sys
from pathlib import Path
data_path, snippet_path = (Path(p) for p in sys.argv[1:3])
sys.path.insert(0, str(data_path.resolve().parents[2] / "scripts"))
from safe_write import write_text
data = json.load(open(data_path))
data.get("traffic", {}).pop("kepler", None)
text = json.dumps(data, indent=2, ensure_ascii=False).replace("Kepler", "Another consumer")
write_text(data_path, text + "\n")
snippet = open(snippet_path).read().replace(", Codex or Kepler", " or Codex").replace("Kepler", "Another consumer")
write_text(snippet_path, snippet)
PY
# the leak scan ran on the built pages before this merge, so check the repo files it wrote
if grep -qiE 'kepler|crypto' "$REPO/research/token-usage/data.json" "$REPO/research/token-usage/section10-snippet.html"; then echo "LEAK: paused-consumer or crypto name in traffic output"; exit 1; fi
# reconcile the daily non-additive series with the totals the build just wrote, then publish them
python3 -I "$REPO/scripts/token-usage/nonadditive_daily.py" "$PAGE/handoff" "$REPO/research/token-usage/nonadditive_daily.json" "$REPO/research/token-usage/data.json"
python3 -I "$REPO/scripts/token-usage/provider_model_toggle.py" "$REPO/research/token-usage/data.html" "$REPO/research/token-usage/data.json" "$REPO/research/token-usage/delegate_yield.csv"
# warn only: it scans pages this data refresh never writes (12-24: a published game stopped it)
( cd "$REPO" && node scripts/check-tokens.mjs ) || echo "WARNING check-tokens failed outside the data refresh; fix it in its own PR"
echo "== $(date +%T) 6c/6 daily table into the repo, then validate it against data.json (one commit definition)"
cp --remove-destination "$PAGE/handoff/daily.csv" "$PAGE/handoff/monthly.csv" "$REPO/research/token-usage/"
python3 -I "$REPO/scripts/token-usage/front_page.py"   # after data.json and daily.csv are final: every number on index.html comes from them
python3 -I "$REPO/scripts/token-usage/validate_daily.py" "$REPO/research/token-usage/daily.csv" "$REPO/research/token-usage/data.json"
python3 -I "$REPO/scripts/data/map_usage.py" "$REPO" || echo "WARNING map_usage.py failed; the agent map keeps its last provider tokens"
echo "== $(date +%T) 7 research/data/: export token series and check shared data"
python3 -I "$REPO/scripts/data/export.py" "$PAGE/handoff"
python3 -I "$REPO/scripts/data/film_tokens.py" "$REPO/research/data/film_tokens.json" >/dev/null || echo "WARNING film_tokens.py failed; the building page keeps its last film figure"
python3 -I "$REPO/scripts/token-usage/restate_drops.py"   # a commit-count drop only needs a "restated" row; without this the check below fails first (12-08)
python3 -I "$REPO/scripts/data/check_data.py" --fresh
echo "== $(date +%T) 7b swarm runs and public prices: the tables every research page reads"
python3 -I "$REPO/scripts/data/prices.py" read || echo "WARNING a price page could not be read; its last price stays"
python3 -I "$REPO/scripts/data/prices.py" apply && python3 "$REPO/scripts/build_meshproof.py" || echo "WARNING the routers page keeps yesterday's numbers"
echo "== $(date +%T) 8 tool-error families for the weekly self-improve pass (written outside the repo, never published)"
python3 -I "$REPO/scripts/token-usage/error_families.py" "$SRC/error_families_daily.csv" || echo "WARNING error_families.py failed; the page is unaffected"
echo "DONE in $((SECONDS/60))m$((SECONDS%60))s: data through $(cat "$ACQ/data_through.txt"). Review 'git diff --stat' and open a PR; do not push to main."
