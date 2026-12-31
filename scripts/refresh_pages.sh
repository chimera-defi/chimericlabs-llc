#!/usr/bin/env bash
# One command: refresh every page fed by this server's data, check it, merge it and wait for the deploy. How-to: scripts/REFRESH.md
# usage: scripts/refresh_pages.sh [tokens|map]    (no argument: both)
set -euo pipefail
PART="${1:-all}"
case "$PART" in all|tokens|map) ;; *) echo "usage: refresh_pages.sh [tokens|map]" >&2; exit 2 ;; esac
SRC="$HOME/workspace/chimericlabs-data-refresh-src"   # the clean main checkout the nightly timer uses
GH=chimera-defi/chimericlabs-llc

if [ "$PART" != map ]; then
  git -C "$SRC" pull -q --ff-only
  # same lock as the nightly run, so the two never overlap
  flock -n "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/token-usage-refresh.lock" bash "$SRC/scripts/token-usage/land.sh"
  sleep 20
  gh run watch "$(gh run list -R "$GH" --workflow pages.yml --branch main -L1 --json databaseId -q '.[0].databaseId')" -R "$GH" --exit-status >/dev/null
fi
if [ "$PART" != tokens ]; then
  bash "$HOME/workspace/agent-swarm-map/weekly.sh"
fi
python3 "$SRC/scripts/page_dates.py"
