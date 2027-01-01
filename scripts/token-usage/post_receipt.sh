#!/usr/bin/env bash
# Reads the last token-usage-refresh run from the journal and posts Result, stage times and peak program memory to the bus.
# usage: post_receipt.sh RECIPIENT   (run by token-usage-receipt.service, 45 min after the refresh timer)
set -euo pipefail
TO="${1:?recipient}"; U=token-usage-refresh.service
case "$TO" in ''|-*|*[!A-Za-z0-9._-]*) echo "post_receipt: refusing recipient: $TO" >&2; exit 1;; esac
ACT=$(systemctl --user show "$U" -p ActiveState --value) || { echo "post_receipt: cannot read $U state" >&2; exit 1; }
case "$ACT" in inactive|failed) ;; *) echo "refresh still running: no receipt"; exit 0;; esac
ID=$(systemctl --user show "$U" -p InvocationID --value); [ -n "$ID" ] || { echo "no run recorded"; exit 1; }
RES=$(systemctl --user show "$U" -p Result --value); WHEN=$(systemctl --user show "$U" -p ExecMainStartTimestamp --value)
LOG=$(journalctl --user "_SYSTEMD_INVOCATION_ID=$ID" -o cat --no-pager 2>/dev/null || true)
STAGES=$(grep -E '^== [0-9:]{8} ' <<<"$LOG" | awk '{split($2,t,":"); s=t[1]*3600+t[2]*60+t[3]; if(p) printf "%s %ds; ", n, s-p; p=s; n=$3}' || true)
TOTAL=$(grep -oE 'DONE in [0-9]+m[0-9]+s' <<<"$LOG" | tail -1 || true)  # the last stage has no later marker: its end is the DONE line
PEAK=$(grep -oE 'mem peak anon=[0-9]+MB' <<<"$LOG" | tail -1 || true)
FAIL=$(grep -E '^FAIL|refusing|Traceback|RuntimeError|[1-9][0-9]* failed checks' <<<"$LOG" | head -3 | cut -c1-160 | tr '\n' '|' | sed 's/|$//' || true)
SUM="token-usage-refresh run $WHEN: Result=$RES. Stages: ${STAGES:-none logged}(last stage ends at ${TOTAL:-no DONE line}). ${PEAK:-no anon peak logged}. ${FAIL}"
BUS=/home/agents/agent-host-chat-control
[ "$(readlink -f "$BUS")" = "$BUS" ] || { echo "post_receipt: refusing symlinked bus repo: $BUS" >&2; exit 1; }
CLI="$BUS/bin/coordination_bus_cli.py"
if [ -L "$CLI" ] || [ -L "$BUS/bin" ] || [ ! -f "$CLI" ] || [ "$(stat -c %h "$CLI")" -ne 1 ]; then echo "post_receipt: refusing symlinked, non-regular or hardlinked bus cli or bin" >&2; exit 1; fi
cd "$BUS"
python3 bin/coordination_bus_cli.py post --idempotency-key "token-receipt-$ID" --sender w7-token-refresh-1214 --recipient "$TO" --kind report --summary "$SUM" >/dev/null
echo "$SUM"
