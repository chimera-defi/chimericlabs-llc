#!/usr/bin/env bash
# Local test for scripts/check_live_pages.sh against a 127.0.0.1 server. Run from repo root; exits 1 on any failed case.
set -u
d=$(mktemp -d); mkdir "$d/built" "$d/live"; fail=0
echo '<p>ok</p>' >"$d/built/a.html"; echo '<p>sp</p>' >"$d/built/my page.html"; echo '<p>p</p>' >"$d/built/page.html"
cp "$d/built/"*.html "$d/live/"
python3 -m http.server --bind 127.0.0.1 18931 --directory "$d/live" >/dev/null 2>&1 &
pid=$!; trap 'kill "$pid"; rm -rf "$d"' EXIT; sleep 1
case_() {  # name want-exit want-substring
  local out rc; out=$(RETRY_WAIT=0 bash scripts/check_live_pages.sh "$d/built" http://127.0.0.1:18931 2>&1); rc=$?
  { [ "$rc" = "$2" ] && [[ $out == *"$3"* ]]; } || { echo "FAIL $1: rc=$rc out=$out"; fail=1; }
}
case_ match 0 "3 of 3 pages served with matching content"
echo '<p>old</p>' >"$d/live/a.html"; case_ stale 1 "STALE a.html"
cp "$d/built/a.html" "$d/live/a.html"; echo '<p>old</p>' >"$d/live/my page.html"; case_ "stale, space in name" 1 "STALE my page.html"
cp "$d/built/my page.html" "$d/live/"; : >"$d/live/a.html"; case_ empty 1 "EMPTY OR MISSING: 200 0 a.html"
# Missing and empty site dirs must fail, not report "0 of 0 pages" success.
out=$(RETRY_WAIT=0 bash scripts/check_live_pages.sh "$d/no-such" http://127.0.0.1:18931 2>&1); rc=$?
{ [ "$rc" = 1 ] && [[ $out == *"does not exist"* ]]; } || { echo "FAIL missing site: rc=$rc out=$out"; fail=1; }
mkdir "$d/empty"
out=$(RETRY_WAIT=0 bash scripts/check_live_pages.sh "$d/empty" http://127.0.0.1:18931 2>&1); rc=$?
{ [ "$rc" = 1 ] && [[ $out == *"no .html pages"* ]]; } || { echo "FAIL empty site: rc=$rc out=$out"; fail=1; }
cp "$d/built/a.html" "$d/live/a.html"; cp "$d/built/my page.html" "$d/live/"
# A page in the site missing from the hash file must still be checked against the built file.
echo '<p>old</p>' >"$d/live/my page.html"
printf '%s  a.html\n' "$(sha256sum <"$d/built/a.html" | cut -d' ' -f1)" >"$d/hashes.txt"
out=$(SITE_HASHES="$d/hashes.txt" RETRY_WAIT=0 bash scripts/check_live_pages.sh "$d/built" http://127.0.0.1:18931 2>&1); rc=$?
{ [ "$rc" = 1 ] && [[ $out == *"STALE my page.html"* ]]; } || { echo "FAIL hash file omits a site page: rc=$rc out=$out"; fail=1; }
case_() {  # same, with CHECK_JOBS=abc: must fail loudly, never pass
  local out rc; out=$(CHECK_JOBS=abc RETRY_WAIT=0 bash scripts/check_live_pages.sh "$d/built" http://127.0.0.1:18931 2>&1); rc=$?
  { [ "$rc" = 2 ] && [[ $out == *"CHECK_JOBS must be"* ]]; } || { echo "FAIL bad jobs: rc=$rc out=$out"; fail=1; }
}
case_
[ $fail = 0 ] && echo "ok check_live_pages"; exit $fail
