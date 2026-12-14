#!/usr/bin/env bash
# Fail if any page in the built site is served empty or non-200 on the live site.
# 12-13: deploy run 49181182421 reported success while 42 pages served 0 bytes.
# Usage: scripts/check_live_pages.sh SITE_DIR BASE_URL
set -uo pipefail
site=${1:?site dir}; base=${2:?base url}; base=${base%/}
bust=${GITHUB_SHA:-$(date +%s)}  # query string skips any cached copy from the previous deploy

fetch() { curl -sS -o /dev/null -m 30 -w '%{http_code} %{size_download}' "$base/$1?v=$bust" 2>/dev/null || echo "000 0"; }

bad=()
total=0
while IFS= read -r page; do
  total=$((total + 1))
  read -r code size < <(fetch "$page")
  # Two retries 20 s apart, in case the CDN is still catching up.
  for _ in 1 2; do
    [ "$code" = 200 ] && [ "$size" -gt 0 ] && break
    sleep 20
    read -r code size < <(fetch "$page")
  done
  [ "$code" = 200 ] && [ "$size" -gt 0 ] || bad+=("$code $size $page")
done < <(cd "$site" && find . -name '*.html' -printf '%P\n' | sort)

if [ ${#bad[@]} -gt 0 ]; then
  printf 'EMPTY OR MISSING: %s\n' "${bad[@]}"
  echo "${#bad[@]} of $total pages failed on $base; re-run the deploy"
  exit 1
fi
echo "$total of $total pages served with content on $base"
