#!/usr/bin/env python3
"""The agent map's tokens by provider, rewritten from research/token-usage/daily.csv after each token refresh.

usage: map_usage.py [REPO]
Only "usage" and "study" in research/agent-swarm-map/data/replay.js change. The provider columns and labels are
token_study.py's, imported from the agent-swarm-map checkout (SWARM_MAP_REPO), which builds the same two fields weekly."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
repo = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[2]
sys.path[:0] = [str(HERE.parents[1]), os.path.expanduser(os.environ.get("SWARM_MAP_REPO") or "~/workspace/agent-swarm-map")]
import token_study  # noqa: E402
from safe_write import write_text  # noqa: E402

os.environ["TOKEN_STUDY_CSV"] = str(repo / "research/token-usage/daily.csv")
path = repo / "research/agent-swarm-map/data/replay.js"
head, body = path.read_text(encoding="utf-8").split(" = ", 1)
data = json.loads(body.rstrip().rstrip(";"))
data.update(token_study.replay_fields(data["days"]))
write_text(path, head + " = " + json.dumps(data, separators=(",", ":")) + ";\n")
print("map provider tokens through", data["study"]["to"])
