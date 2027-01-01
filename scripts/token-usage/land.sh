#!/usr/bin/env bash
# Unattended landing of a data-only refresh: refresh in a scratch worktree, open a PR, merge it with a merge commit when the LOCAL checks pass (main has no required GitHub checks).
# usage: land.sh            (run nightly by token-usage-refresh.timer and by scripts/refresh_pages.sh; merging deploys the live site)
# Refuses to land anything outside research/ and docs/. Never force-pushes; keeps the branch. Exit 1 = read the journal.
set -euo pipefail
[ "$#" -eq 0 ] || { echo "usage: land.sh takes no arguments (run by token-usage-refresh.service)" >&2; exit 2; }
MAIN="$(cd "$(dirname "$0")/../.." && pwd)"; GH=chimera-defi/chimericlabs-llc
DAY=$(date -u +%F); BR="data-refresh/$DAY"; WT="$HOME/workspace/chimericlabs-data-refresh"
_w="$WT"
while [ "$_w" != "$HOME" ] && [ "$_w" != "/" ]; do
  [ -L "$_w" ] && { echo "land.sh: refusing symlinked worktree path: $_w" >&2; exit 1; }
  _w=$(dirname "$_w")
done
[ -L "$HOME" ] && { echo "land.sh: refusing symlinked HOME: $HOME" >&2; exit 1; }
git -C "$MAIN" fetch -q origin main:refs/remotes/origin/main
BASE=refs/remotes/origin/main
if git -C "$MAIN" ls-remote --exit-code --heads origin "refs/heads/$BR" >/dev/null 2>&1; then
  git -C "$MAIN" fetch -q origin "+refs/heads/$BR:refs/remotes/origin/$BR"
  BASE="refs/remotes/origin/$BR"
  if git -C "$MAIN" show-ref --verify --quiet "refs/heads/$BR" \
     && git -C "$MAIN" merge-base --is-ancestor "$BASE" "refs/heads/$BR"; then
    BASE="refs/heads/$BR"
  fi
elif git -C "$MAIN" show-ref --verify --quiet "refs/heads/$BR"; then
  BASE="refs/heads/$BR"
fi
git -C "$MAIN" worktree remove --force "$WT" 2>/dev/null || true
git -C "$MAIN" worktree add -q -B "$BR" "$WT" "$BASE"
cd "$WT"
git merge -q --no-edit refs/remotes/origin/main
BASE_OUT=$(git diff --name-only refs/remotes/origin/main...HEAD -- . ':!research' ':!docs')
[ -z "$BASE_OUT" ] || { echo "refusing: reused branch has files outside research/ and docs/:"; echo "$BASE_OUT"; exit 1; }
if git diff -U0 --no-color refs/remotes/origin/main...HEAD | awk '/^diff --git /{h=0;next} /^@@ /{h=1;next} h && /^\+/{print substr($0,2)}' | grep -iE 'hetzner|P&L|not for public|private;|costs_ledger|claude-session|claude\.ai/'; then echo "refusing: leak string on the reused branch"; exit 1; fi
# The service peak includes cached files. Sample both components independently.
sample_memory() {
  local stat key bytes anon=0 file=0 peak_anon=0 peak_file=0 sleeper=
  stat="/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.stat"
  trap 'if [[ -n $sleeper ]]; then kill "$sleeper" 2>/dev/null || :; wait "$sleeper" || :; fi
        echo "mem peak anon=${peak_anon}MB file=${peak_file}MB"; exit 0' TERM
  while :; do
    while read -r key bytes; do
      case "$key" in
        anon) anon=$((bytes / 1000000)) ;;
        file) file=$((bytes / 1000000)) ;;
      esac
    done < "$stat"
    if (( anon > peak_anon )); then peak_anon=$anon; fi
    if (( file > peak_file )); then peak_file=$file; fi
    echo "mem anon=${anon}MB file=${file}MB"
    sleep 5 & sleeper=$!
    wait "$sleeper"
    sleeper=
  done
}
sample_memory & SAMPLER=$!
trap 'kill "$SAMPLER" 2>/dev/null || :; wait "$SAMPLER" || :' EXIT
bash scripts/token-usage/refresh.sh                       # a full run: --quick would fill new days with zero commits
python3 scripts/token-usage/restate_drops.py             # a commit-count drop only needs a 'restated' row: add it with the old and new counts
python3 scripts/data/check_data.py --fresh
python3 scripts/build_building_page.py            # regenerate: it follows research/data
python3 scripts/build_building_page.py --check
python3 scripts/build_agent_speed_page.py          # its provider table follows research/data/swarm_daily.csv
python3 scripts/token-usage/front_page.py --check # the short page's numbers match its data
python3 scripts/share.py check .                  # Deploy Pages runs this; a page without share tags blocks the deploy after the merge
# share.py apply (run by refresh.sh for the generator page) reorders tags on other pages: keep only the refresh's own paths
git checkout -q -- . ':!research/data' ':!research/token-usage' ':!research/building' ':!research/agent-swarm-speed/index.html' ':!research/lane-bench/data.json' ':!research/lane-bench/index.html' ':!research/wren/index.html' ':!research/claudefolio/index.html' ':!research/routers' ':!research/meshproof' ':!research/inference-prices' ':!research/agent-swarm-map/data/replay.js' ':!docs'
git add -A
if [ -n "$(git status --porcelain)" ]; then
  OUT=$(git diff --cached --name-only -- . ':!research' ':!docs')
  [ -z "$OUT" ] || { echo "refusing: files outside research/ and docs/:"; echo "$OUT"; exit 1; }
  # the same leak grep as the manual pre-push gate, over added lines only (not removals or file headers)
  if git diff --cached -U0 --no-color | awk '/^diff --git /{h=0;next} /^@@ /{h=1;next} h && /^\+/{print substr($0,2)}' | grep -iE 'hetzner|P&L|not for public|private;|costs_ledger|claude-session|claude\.ai/'; then echo "refusing: leak string in the staged diff"; exit 1; fi
  # lane-bench data is public numbers only: no private fields may appear in it
  if git diff --cached --name-only | grep -qx 'research/lane-bench/data.json' && git diff --cached -U0 -- research/lane-bench/data.json | grep -iE '^\+.*"[^"]*(api_key|secret|password|session_text|transcript|prompt|balance|monthly_price|plan_price|quota)[^"]*"[[:space:]]*:'; then echo "refusing: private field in lane-bench data"; exit 1; fi
  git commit -q -m "Data refresh through $DAY (unattended)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
elif [ -z "$(git rev-list refs/remotes/origin/main..HEAD)" ]; then
  echo "nothing changed"; exit 0
fi
OUT=$(git diff --name-only refs/remotes/origin/main...HEAD -- . ':!research' ':!docs')
[ -z "$OUT" ] || { echo "refusing: files outside research/ and docs/:"; echo "$OUT"; exit 1; }
if git diff -U0 --no-color refs/remotes/origin/main...HEAD | awk '/^diff --git /{h=0;next} /^@@ /{h=1;next} h && /^\+/{print substr($0,2)}' | grep -iE 'hetzner|P&L|not for public|private;|costs_ledger|claude-session|claude\.ai/'; then echo "refusing: leak string in the branch diff"; exit 1; fi
if git diff -U0 --no-color refs/remotes/origin/main...HEAD -- research/lane-bench/data.json | grep -iE '^\+.*"[^"]*(api_key|secret|password|session_text|transcript|prompt|balance|monthly_price|plan_price|quota)[^"]*"[[:space:]]*:'; then echo "refusing: private field in lane-bench data"; exit 1; fi
git push -q origin "$BR"
if ! URL=$(gh pr create -R "$GH" --base main --head "$BR" --title "Data refresh through $DAY" --body "Unattended refresh by token-usage-refresh.service. Data-only diff; check_data.py --fresh and the building check passed before this PR.

🤖 Generated with [Claude Code](https://claude.com/claude-code)"); then
  URL=$(gh pr view "$BR" -R "$GH" --json url --jq .url)
fi
gh pr merge "$URL" -R "$GH" --merge && echo "landed $URL"
