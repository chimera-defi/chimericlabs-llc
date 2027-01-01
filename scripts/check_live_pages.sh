#!/usr/bin/env bash
# Fail if any page in the built site is served empty, non-200, or with a body that differs from the built file (STALE).
# 12-13: deploy run 49181182421 reported success while 42 pages served 0 bytes.
# Usage: scripts/check_live_pages.sh SITE_DIR BASE_URL
set -uo pipefail
site=${1:?site dir}; base=${2:?base url}; base=${base%/}
while [ "$site" != / ] && [ "${site%/}" != "$site" ]; do site=${site%/}; done
# Unique per run and attempt, so a re-dispatch of the same commit skips the cached copy too.
bust=${GITHUB_RUN_ID:-$(date +%s)}-${GITHUB_RUN_ATTEMPT:-1}
jobs=${CHECK_JOBS:-8}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo "CHECK_JOBS must be a positive integer, got '$jobs'" >&2; exit 2; }
(( ${#jobs} <= 10 && 10#$jobs <= 2147483647 )) || { echo "CHECK_JOBS must be at most 2147483647, got '$jobs'" >&2; exit 2; }

# curl prints "000 0" itself when the request fails.
export site base bust
hashes=${SITE_HASHES:-}; export hashes
fetch() { curl -sS -o "$2" -m 30 -w '%{http_code} %{size_download}' "$base/${1// /%20}?v=$bust" 2>/dev/null; }
check_one() {  # prints a failure as "code size<TAB>path" or "STALE<TAB>path" (paths may hold spaces)
  local page=$1 tmp code size
  tmp=$(mktemp) || { printf '000 0\t%s\n' "$page"; return; }
  read -r code size < <(fetch "$page" "$tmp")
  if [ "$code" != 200 ] || [ "${size:-0}" -eq 0 ]; then printf '%s %s\t%s\n' "$code" "$size" "$page"
  elif [ "$(sha256sum <"$tmp" | cut -d' ' -f1)" != "$(expected_hash "$page")" ]; then printf 'STALE\t%s\n' "$page"; fi
  rm -f "$tmp"
}
expected_hash() { # the built hash for a page: the SITE_HASHES entry if present, else the built file
  local page=$1 h
  if [ -n "$hashes" ]; then
    h=$(p="$page" awk 'substr($0,67)==ENVIRON["p"] {print substr($0,1,64); exit}' "$hashes")
    if [ -n "$h" ]; then printf '%s\n' "$h"; return; fi
  fi
  sha256sum <"$site/$page" | cut -d' ' -f1
}
export -f fetch check_one expected_hash

check() {  # prints failures in page order, $jobs requests at a time; a fan-out error fails every page
  local pages=("$@") idx out rc page
  out=$(for idx in "${!pages[@]}"; do printf '%s\0%s\0' "$idx" "${pages[$idx]}"; done |
    xargs -0 -r -P "$jobs" -n 2 bash -c '
      result=$(check_one "$2")
      if [ -n "$result" ]; then printf "%s\t%s\n" "$1" "$result"; fi
    ' _; exit "${PIPESTATUS[1]}"); rc=$?
  if [ $rc -ne 0 ]; then for page in "${pages[@]}"; do printf '000 0\t%s\n' "$page"; done; return; fi
  [ -n "$out" ] && printf '%s\n' "$out" | sort -n | cut -f2-
  return 0
}

if [ -n "$hashes" ] && [ ! -f "$hashes" ]; then echo "check_live_pages: hash file $hashes does not exist" >&2; exit 1; fi
if [ -L "$site" ]; then echo "check_live_pages: site dir $site is a symlink" >&2; exit 1; fi
if [ -d "$site" ]; then
  if [ -n "$hashes" ]; then
    # The hash file is the source of expected hashes, but the built site defines the pages to check.
    mapfile -t pages < <( { awk '{print substr($0,67)}' "$hashes"; (cd "$site" && find . -name '*.html' -printf '%P\n'); } | sort -u)
  else
    mapfile -t pages < <(cd "$site" && find . -name '*.html' -printf '%P\n' | sort)
  fi
elif [ -n "$hashes" ]; then
  # Hash-file-only caller without the built site: check exactly the pinned pages, as before.
  mapfile -t pages < <(awk '{print substr($0,67)}' "$hashes" | sort)
else
  echo "check_live_pages: site dir $site does not exist" >&2; exit 1
fi
if [ ${#pages[@]} -eq 0 ]; then echo "check_live_pages: no .html pages in $site" >&2; exit 1; fi
# A page name goes raw into the request URL, so only name-shaped paths may be fetched.
unsafe=$(printf '%s\n' "${pages[@]}" | grep -Ev '^[A-Za-z0-9][A-Za-z0-9 ._/-]*$'; printf '%s\n' "${pages[@]}" | grep -E '(^|/)\.\.(/|$)')
if [ -n "$unsafe" ]; then echo "check_live_pages: unsafe page name" >&2; exit 2; fi
if [ -d "$site" ]; then
  for page in "${pages[@]}"; do
    p=$site
    IFS=/ read -ra parts <<< "$page"
    for part in "${parts[@]}"; do
      p=$p/$part
      [ -L "$p" ] && { echo "check_live_pages: symlinked page $page" >&2; exit 2; }
    done
  done
fi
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
