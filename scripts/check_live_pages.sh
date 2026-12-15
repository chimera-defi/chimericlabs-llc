#!/usr/bin/env bash
# Fail if any page in the built site is served empty, non-200, or with a body that differs from the built file (STALE).
# 12-13: deploy run 49181182421 reported success while 42 pages served 0 bytes.
# Usage: scripts/check_live_pages.sh SITE_DIR BASE_URL
set -uo pipefail
site=${1:?site dir}; base=${2:?base url}; base=${base%/}
# Unique per run and attempt, so a re-dispatch of the same commit skips the cached copy too.
bust=${GITHUB_RUN_ID:-$(date +%s)}-${GITHUB_RUN_ATTEMPT:-1}

# curl prints "000 0" itself when the request fails.
export site base bust
fetch() { curl -sS -o "$2" -m 30 -w '%{http_code} %{size_download}' "$base/${1// /%20}?v=$bust" 2>/dev/null; }
check_one() {  # prints a failure as "code size<TAB>path" or "STALE<TAB>path" (paths may hold spaces)
  local page=$1 tmp code size
  tmp=$(mktemp) || { printf '000 0\t%s\n' "$page"; return; }
  read -r code size < <(fetch "$page" "$tmp")
  if [ "$code" != 200 ] || [ "${size:-0}" -eq 0 ]; then printf '%s %s\t%s\n' "$code" "$size" "$page"
  elif [ "$(sha256sum <"$tmp")" != "$(sha256sum <"$site/$page")" ]; then printf 'STALE\t%s\n' "$page"; fi
  rm -f "$tmp"
}
export -f fetch check_one

check() {  # prints failures in page order, ${CHECK_JOBS:-8} requests at a time
  local pages=("$@") idx
  for idx in "${!pages[@]}"; do printf '%s\0%s\0' "$idx" "${pages[$idx]}"; done |
    xargs -0 -r -P "${CHECK_JOBS:-8}" -n 2 bash -c '
      result=$(check_one "$2")
      if [ -n "$result" ]; then printf "%s\t%s\n" "$1" "$result"; fi
    ' _ | sort -n | cut -f2-
}

mapfile -t pages < <(cd "$site" && find . -name '*.html' -printf '%P\n' | sort)
mapfile -t bad < <(check "${pages[@]}")
# Two batch retries 20 s apart, in case the CDN is still catching up.
for _ in 1 2; do
  [ ${#bad[@]} -eq 0 ] && break
  sleep "${RETRY_WAIT:-20}"
  mapfile -t bad < <(check "${bad[@]#*$'\t'}")
done

if [ ${#bad[@]} -gt 0 ]; then
  printf '%s\n' "${bad[@]}" | grep -v '^STALE' | sed 's/^/EMPTY OR MISSING: /; s/\t/ /'
  printf '%s\n' "${bad[@]}" | grep '^STALE' | tr '\t' ' ' || true
  echo "${#bad[@]} of ${#pages[@]} pages failed on $base; re-run the deploy"
  exit 1
fi
echo "${#pages[@]} of ${#pages[@]} pages served with matching content on $base"
