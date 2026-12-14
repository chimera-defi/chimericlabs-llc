#!/usr/bin/env bash
# Reads the last token-usage-refresh run from the journal and posts Result, stage times and peak program memory to the bus.
# usage: post_receipt.sh RECIPIENT   (run by token-usage-receipt.service, 45 min after the refresh timer)
set -euo pipefail
TO="${1:?recipient}"; U=token-usage-refresh.service
ID=$(systemctl --user show "$U" -p InvocationID --value)
RES=$(systemctl --user show "$U" -p Result --value); WHEN=$(systemctl --user show "$U" -p ExecMainStartTimestamp --value)
LOG=$(journalctl --user "_SYSTEMD_INVOCATION_ID=$ID" -o cat --no-pager 2>/dev/null || true)
STAGES=$(grep -E '^== [0-9:]{8} ' <<<"$LOG" | awk '{split($2,t,":"); s=t[1]*3600+t[2]*60+t[3]; if(p) printf "%s %ds; ", n, s-p; p=s; n=$3}')
PEAK=$(grep -oE 'mem peak anon=[0-9]+MB' <<<"$LOG" | tail -1 || true)
FAIL=$(grep -E '^FAIL|failed checks' | grep -vE '^0 failed' <<<"$LOG" | head -3 | cut -c1-160 | tr '\n' '|' || true)
SUM="token-usage-refresh run $WHEN: Result=$RES. Stages: ${STAGES:-none logged}. ${PEAK:-no anon peak logged}. ${FAIL}"
cd /home/agents/agent-host-chat-control
python3 bin/coordination_bus_cli.py post --idempotency-key "token-receipt-$ID" --sender w7-token-refresh-1214 --recipient "$TO" --kind report --summary "$SUM" >/dev/null
echo "$SUM"
