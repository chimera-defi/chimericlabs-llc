#!/usr/bin/env bash
# Local test: matching page passes; edited copy gives STALE; empty page gives EMPTY. Run from repo root.
set -u
d=$(mktemp -d); mkdir "$d/built" "$d/live"
echo '<p>ok</p>' >"$d/built/a.html"; cp "$d/built/a.html" "$d/live/a.html"
python3 -m http.server --bind 127.0.0.1 18931 --directory "$d/live" >/dev/null 2>&1 &
pid=$!; trap 'kill "$pid"; rm -rf "$d"' EXIT; sleep 1
run() { bash scripts/check_live_pages.sh "$d/built" http://127.0.0.1:18931 2>&1; echo "exit $?"; }
echo "--match"; run
echo '<p>old</p>' >"$d/live/a.html"; echo "--stale"; run
: >"$d/live/a.html"; echo "--empty"; run
