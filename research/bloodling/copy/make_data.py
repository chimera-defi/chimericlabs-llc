#!/usr/bin/env python3
"""data.json for the article, from a checkout of github.com/chimera-defi/blood-finetune.
usage: make_data.py BLOOD_FINETUNE_DIR
Scores are counted from results/. The other figures are typed below with their source file, and the
script fails if that file no longer says them. Reinforcement learning: fill RL when a score is public."""
import json, pathlib, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "scripts"))
from safe_write import check_input, write_text  # noqa: E402

here = pathlib.Path(__file__).parent
# The reinforcement learning result is added by hand in data.json, as "rl": {"solved": N, "of": N, "before": N,
# "source": "SCORES.md"}. It is read back here, so a rebuild from the repo keeps it.
old = here / "data.json"
kept = json.loads(check_input(old).read_text()) if old.exists() else {}
rl = kept.get("rl")
rlt = kept.get("rlt")
others = kept.get("others")
posts = kept.get("posts") or [{"label": x, "url": None} for x in ("Launch post", "Follow-up post", "X article")]
repo = pathlib.Path(sys.argv[1])
read = lambda f: (repo / f).read_text()
rows = lambda f: [json.loads(l) for l in read("results/" + f + ".jsonl").splitlines()]
sources = {}


def solved(key, f):
    sources[key] = "results/" + f + ".jsonl"
    return sum(bool(r["passed"]) for r in rows(f))


def said(key, value, f, text):
    assert text in read(f), (f, text)
    sources[key] = f
    return value


n = {
    "before": solved("before", "inkling-2-small-untrained-direct"),
    "manual_at_once": solved("manual_at_once", "inkling-2-small-untrained-direct-guide"),
    "after": solved("after", "inkling-2-small-r4-pass2"),
    "tasks": said("tasks", 129, "SCORES.md", "129 held-out tasks"),
    "apart": said("apart", 122, "SCORES.md", "On those 122"),
    "apart_after": said("apart_after", 98, "SCORES.md", "solves 98"),
    "apart_before": said("apart_before", 9, "SCORES.md", "| 9 | 0.0.22 | [inkling-2-small-untrained-direct]"),
    # the published row: judged on Blood 0.0.25 (85 on 0.0.22)
    "manual_think": said("manual_think", 86, "SCORES.md", "solves 86 (85 on 0.0.22)"),
    "deepseek_guide": said("deepseek_guide", 75, "SCORES.md", "| yes | 75 (58%) |"),
    "glm_guide": said("glm_guide", 42, "SCORES.md", "| yes | 42 (33%) |"),
    "close": said("close", 7, "METHOD.md", "found 7 of the 129 test tasks too close"),
    "algo_tasks": said("algo_tasks", 92, "README.md", "92 general algorithm tasks"),
    "feature_tasks": said("feature_tasks", 37, "README.md", "37 tasks on Blood features"),
    "won": said("won", 30, "SCORES.md", "gained 30 tasks and lost 11"),
    "lost": said("lost", 11, "SCORES.md", "gained 30 tasks and lost 11"),
    "r1_tasks": said("r1_tasks", 18, "METHOD.md", "| 1 | 18 | 0 | 300 |"),
    "r2_tasks": said("r2_tasks", 302, "METHOD.md", "| 302 | 96 | 300 others |"),
    "fixes": said("fixes", 96, "METHOD.md", "| 302 | 96 | 300 others |"),
    "functions": said("functions", 300, "METHOD.md", "| 1 | 18 | 0 | 300 |"),
    "r3_programs": said("r3_programs", 150, "METHOD.md", "plus 150 whole programs and 50 repairs"),
    "r3_repairs": said("r3_repairs", 50, "METHOD.md", "plus 150 whole programs and 50 repairs"),
    "r4_programs": said("r4_programs", 324, "METHOD.md", "plus 324 whole programs and 84 repairs"),
    "r4_repairs": said("r4_repairs", 84, "METHOD.md", "plus 324 whole programs and 84 repairs"),
    "params_total": said("params_total", 594, "README.md", "594 billion parameters"),
    "params_active": said("params_active", 17, "README.md", "17 billion of them active"),
    "manual_chars": said("manual_chars", 47000, "README.md", "47,000-character"),
    "tok_before": said("tok_before", 9389, "SCORES.md", "| 9 of 129 | 9,389 |"),
    "tok_manual": said("tok_manual", 31519, "SCORES.md", "| 86 of 129 | 31,519 |"),
    "tok_after": said("tok_after", 727, "SCORES.md", "| 105 of 129 | 727 |"),
    "programs": said("programs", 100, "SCORES.md", "The first 100 Ag-LiveCodeBench-X problems"),
    "p_before": solved("p_before", "public/inkling-2-small-untrained-direct"),
    "p_r3": solved("p_r3", "public/bloodling-r3-blood"),
    "p_r2": solved("p_r2", "public/bloodling-blood"),
    "p_r4": solved("p_r4", "public/bloodling-r4-blood"),
    "p_python": solved("p_python", "public/bloodling-r4-python"),
    "p_think_before": solved("p_think_before", "public/inkling-2-small-untrained-guide-think-e02"),
    "p_think_after": solved("p_think_after", "public/bloodling-r4-guide-think-e02"),
    "tools": said("tools", 12, "SCORES.md", "| 1 of 12 |"),
    "tools_after": said("tools_after", 1, "SCORES.md", "| yes | 1 of 12 |"),
    "tools_noguide": said("tools_noguide", 0, "SCORES.md", "| no | 0 of 12 |"),
    "tools_original": said("tools_original", 8, "SCORES.md", "| 8 of 12 |"),
    "e_cap": said("e_cap", 35, "SCORES.md", "on 35 of its first 48 answers"),
    "e_first": said("e_first", 48, "SCORES.md", "on 35 of its first 48 answers"),
}
passes = []
for rnd, count in ((1, 3), (2, 2), (3, 2), (4, 2)):
    passes.append([solved("round%d_pass%d" % (rnd, p), "inkling-2-small-r%d-pass%d" % (rnd, p)) for p in range(1, count + 1)])

# one character per task, the same order in every grid
order = sorted(r["id"] for r in rows("inkling-2-small-r4-pass2"))
grid = lambda f: "".join("1" if {r["id"]: r["passed"] for r in rows(f)}[i] else "0" for i in order)
example = next(r for r in rows("inkling-2-small-r4-pass2") if r["id"].endswith("|int_to_roman"))
assert example["passed"]

data = {
    "source_repo": "https://github.com/chimera-defi/blood-finetune",
    "source_commit": subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
    "base_name": "Inkling 2 Small",
    "teacher_name": "DeepSeek V4.1 Flash",
    "rl_started": "28 December",
    "rl": rl,
    "rlt": rlt,
    "others": others,
    "posts": posts,
    "n": n,
    "passes": passes,
    "grid_before": grid("inkling-2-small-untrained-direct"),
    "grid_manual": grid("inkling-2-small-guide"),
    "grid_after": grid("inkling-2-small-r4-pass2"),
    "example": example["code"].rstrip(),
    "sources": sources,
}
write_text(here / "data.json", json.dumps(data, indent=1) + "\n")
print("data.json", n["before"], n["manual_think"], n["after"], passes)
