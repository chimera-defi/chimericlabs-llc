#!/usr/bin/env bash
# Weekly Fable review of the token-usage page and its checks; posts the findings to the bus and logs the use in fable-ledger.md.
# usage: fable_review.sh RECIPIENT   (run by token-usage-fable-review.timer)
set -euo pipefail
post() { (cd "$BUS" && python3 bin/coordination_bus_cli.py post --idempotency-key "token-fable-$(date +%G-%V)-$2" --sender w7-token-refresh-1214 --recipient "$TO" --kind report --summary "$1" >/dev/null); }
fail() { echo "$1"; post "Weekly Fable review of token-usage FAILED: $1" fail || true; exit 1; }
TO="${1:?recipient}"; case "$TO" in ''|-*|*[!A-Za-z0-9._-]*) echo "fable_review: refusing recipient: $TO" >&2; exit 1;; esac; BUS=/home/agents/agent-host-chat-control; REPO=$HOME/workspace/chimericlabs-data-refresh-src; GEN=$HOME/claude-usage-audit/dashboard-v5-20261031
for f in "$REPO/scripts/token-usage/refresh.sh" "$GEN/check_v5.py"; do [ -r "$f" ] || { fail "missing input $f"; }; [ -f "$f" ] && [ ! -L "$f" ] || { fail "refusing symlinked or non-regular input $f"; }; [ "$(stat -c %h "$f")" -le 1 ] || { fail "refusing hardlinked input $f"; }; done
part() { head -c "$2" "$1"; [ "$(stat -c %s "$1")" -le "$2" ] || echo "[truncated at $2 of $(stat -c %s "$1") bytes]"; }
# the files go in the prompt: a tool-using headless run did not finish in 15 min on this host
P="Review the token-usage refresh pipeline (refresh.sh) and its checker (check_v5.py), both below. Report at most 5 findings, most serious first, each as file:line, the problem, the fix. Look for checks that can pass on a wrong page, numbers that can disagree with their source, silently dropped data, timeouts that fail under load, and stages that re-read unchanged files. Reply with the findings only.
=== refresh.sh ===
$(part "$REPO/scripts/token-usage/refresh.sh" 25000)
=== check_v5.py ===
$(part "$GEN/check_v5.py" 150000)"
OUT=$(printf '%s' "$P" | timeout 14m claude -p --model fable --tools "") || fail "fable call failed or timed out (rc=$?)"
OUT=$(cut -c1-600 <<<"$OUT" | head -c 3500 || true)  # head closes early; ignore cut's SIGPIPE under pipefail
[ -n "$OUT" ] || fail "fable returned nothing"
post "Weekly Fable review, token-usage: $OUT" ok || echo "warning: findings post failed" >&2
printf '| %s | w7-token-refresh-1214 | weekly reviewer (Fable) of the token-usage page, pipeline and check_v5 | timer token-usage-fable-review |\n' "$(date +%F)" >> "$HOME/.config/crss/fable-ledger.md"
echo "$OUT"
