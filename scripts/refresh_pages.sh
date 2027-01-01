#!/usr/bin/env bash
# One command: refresh every page fed by this server's data, check it, merge it and wait for the deploy. How-to: scripts/REFRESH.md
# usage: scripts/refresh_pages.sh [tokens|map]    (no argument: both)
set -euo pipefail
PART="${1:-all}"
case "$PART" in all|tokens|map) ;; *) echo "usage: refresh_pages.sh [tokens|map]" >&2; exit 2 ;; esac
SRC="$HOME/workspace/chimericlabs-data-refresh-src"   # the clean main checkout the nightly timer uses
GH=chimera-defi/chimericlabs-llc

refuse_symlink_path() {
  local path="$1"
  while [ "$path" != "$HOME" ] && [ "$path" != / ]; do
    [ -L "$path" ] && { echo "refresh_pages.sh: refusing symlinked path: $path" >&2; exit 1; }
    path=$(dirname "$path")
  done
}
refuse_symlink_path "$SRC"

if [ "$PART" = all ]; then   # a failed half does not stop the other
  rc=0; bash "$0" tokens || rc=$?; bash "$0" map || rc=$?; exit "$rc"
fi

if [ "$PART" != map ]; then
  [ -d "$SRC" ] || gh repo clone "$GH" "$SRC"
  git -C "$SRC" pull -q --ff-only
  BEFORE=$(git -C "$SRC" rev-parse HEAD)
  # same lock as the nightly run, so the two never overlap
  flock -n "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/token-usage-refresh.lock" bash "$SRC/scripts/token-usage/land.sh"
  git -C "$SRC" pull -q --ff-only
  SHA=$(git -C "$SRC" rev-parse HEAD); RUN=
  if [ "$SHA" != "$BEFORE" ]; then
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do   # GitHub queues the deploy some seconds after the merge
      RUN=$(gh run list -R "$GH" --workflow pages.yml --commit "$SHA" -L1 --json databaseId -q '.[0].databaseId')
      [ -z "$RUN" ] || break
      sleep 10
    done
    [ -n "$RUN" ] || { echo "FAIL no Pages deploy for $SHA"; exit 1; }
    gh run watch "$RUN" -R "$GH" --exit-status >/dev/null
  fi
fi
if [ "$PART" != tokens ]; then
  WEEKLY="$HOME/workspace/agent-swarm-map/weekly.sh"
  refuse_symlink_path "$WEEKLY"
  bash -l "$WEEKLY"   # a login shell, as swarm-map-weekly.service runs it
fi
python3 "$SRC/scripts/page_dates.py"
