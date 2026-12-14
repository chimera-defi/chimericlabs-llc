#!/usr/bin/env bash
# Weekly Fable review of the token-usage page and its checks; posts the findings to the bus and logs the use in fable-ledger.md.
# usage: fable_review.sh RECIPIENT   (run by token-usage-fable-review.timer)
set -euo pipefail
TO="${1:?recipient}"; REPO=$HOME/workspace/chimericlabs-data-refresh-src; GEN=$HOME/claude-usage-audit/dashboard-v5-20261031
# the files go in the prompt: a tool-using headless run did not finish in 15 min on this host
P="Review the token-usage refresh pipeline (refresh.sh) and its checker (check_v5.py), both below. Report at most 5 findings, most serious first, each as file:line, the problem, the fix. Look for checks that can pass on a wrong page, numbers that can disagree with their source, silently dropped data, timeouts that fail under load, and stages that re-read unchanged files. Reply with the findings only.
=== refresh.sh ===
$(head -c 25000 "$REPO/scripts/token-usage/refresh.sh")
=== check_v5.py ===
$(head -c 40000 "$GEN/check_v5.py")"
OUT=$(printf '%s' "$P" | timeout 10m claude -p --model fable --tools "") || { echo "fable call failed or timed out (rc=$?)"; exit 1; }
OUT=$(cut -c1-600 <<<"$OUT" | head -c 3500)
[ -n "$OUT" ] || { echo "fable returned nothing"; exit 1; }
printf '| %s | w7-token-refresh-1214 | weekly reviewer (Fable) of the token-usage page, pipeline and check_v5 | timer token-usage-fable-review |\n' "$(date +%F)" >> "$HOME/.config/crss/fable-ledger.md"
cd /home/agents/agent-host-chat-control
python3 bin/coordination_bus_cli.py post --idempotency-key "token-fable-$(date +%G-%V)" --sender w7-token-refresh-1214 --recipient "$TO" --kind report --summary "Weekly Fable review, token-usage: $OUT" >/dev/null
echo "$OUT"
