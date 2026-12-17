#!/usr/bin/env python3
"""Delegate yield per lane and week: tokens against landed quality work (OUT_HTML OUT_JSON OUT_CSV COMMITS_CSV HANDOFF_DIR REPO)."""
import csv, datetime, json, os, re, sqlite3, subprocess, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
HOME = os.path.expanduser("~")
SWARM = os.environ.get("SWARM_DIR", "/home/agents/.sessions/launcher-ledger/swarm")
LANES = ["DeepSeek", "DeepSeek free", "HY4 free", "MiMo free", "Codex", "Gemini", "Grok", "Devin", "SubQ", "Claude Haiku", "Claude Sonnet", "Claude Opus", "Claude Fable"]
RUN_LANE = {"deepseek": "DeepSeek", "free": "DeepSeek free", "hy4free": "HY4 free", "mimofree": "MiMo free", "savant": "SubQ", "savantgo": "SubQ", "subq": "SubQ", "devin": "Devin", "grok": "Grok"}
START = "2026-05-24"
FIELDS = ["calls", "runs", "tokens", "cost", "produced", "landed", "not_quality", "quality", "prs", "no_commit", "runs_with_commit", "branches", "branches_landed"]
COLS = ["lane", "week", "calls", "runs", "tokens", "cost_usd", "commits_produced", "commits_landed", "test_or_format_only", "quality_landed", "prs_merged", "no_commit_runs", "share_runs_with_commit", "share_branches_landed", "tokens_per_landed_commit", "tokens_per_merged_pr", "flag", "rank"]
FORMAT_RX = re.compile(r"^(?:style(?:\([^)]*\))?!?:\s|(?:reformat|format(?:ting)?|whitespace)\b)|\b(?:reformat|formatting|whitespace)[ -]*(?:only|cleanup|clean-up|pass)\b", re.I)
def rows(path):
    with open(path, encoding="utf-8", newline="") as fh: return list(csv.DictReader(fh))
def week_of(day):
    d = datetime.date.fromisoformat(day[:10]); return (d - datetime.timedelta(days=d.weekday())).isoformat()
def blank(): return dict.fromkeys(FIELDS, 0) | {"cost": None, "tokens_known": False, "cost_known": False}
def add(dst, f, v):
    if f == "cost":
        if v is not None: dst["cost"] = (dst["cost"] or 0.0) + float(v); dst["cost_known"] = True
    else: dst[f] += v
def lane_of_text(text):
    t = (text or "").lower()
    for pat, lane in ((r"hy4", "HY4 free"), (r"mimo", "MiMo free"), (r"deepseek[^,|]*free", "DeepSeek free"), (r"deepseek|opencode", "DeepSeek"), (r"subq|savant", "SubQ"), (r"devin", "Devin"), (r"grok", "Grok"),
                      (r"gemini|hydrogen|neon|antigravity|google", "Gemini"), (r"haiku", "Claude Haiku"), (r"fable", "Claude Fable"),
                      (r"opus", "Claude Opus"), (r"sonnet", "Claude Sonnet"), (r"gpt|codex|astra|openai", "Codex")):
        if re.search(pat, t): return lane
    return None
def lane_of_coauthors(text):
    for name in (text or "").split("|"):
        n = name.strip()
        if not n or re.search(r"^(chimera|x|\*\* chimera|\$coauthor|claude)$", n, re.I): continue
        lane = lane_of_text(n)
        if lane: return lane
    return None
def classify_commit(r):
    parts = {c: int(r.get("added_" + c) or 0) + int(r.get("removed_" + c) or 0) for c in ("src", "test", "doc", "cfg", "other", "noise")}
    if parts["test"] and not any(parts[c] for c in ("src", "doc", "cfg", "other", "noise")): return "test"
    if not parts["test"] and FORMAT_RX.search(r.get("subject") or ""): return "format"
    return ""
def status_rows():
    return [line.rstrip("\n").split("\t") for line in open(os.path.join(SWARM, "STATUS.tsv"), encoding="utf-8") if len(line.split("\t")) >= 4]
def done_state(p): return p[3] == "ok" or p[3].startswith(("fail", "quota", "rejected"))
def receipt_commits(p):
    m = re.search(r"commits=(\d+)\s+sha=([0-9a-f]+)", p[4] if len(p) > 4 else "")
    return (int(m.group(1)), m.group(2)) if m else (0, "")
def swarm_ledger(acc, status, id_lane, branch_lane, sha_lane):
    lp = os.path.join(SWARM, "landed.txt")
    landed = {x.strip() for x in open(lp, encoding="utf-8") if x.strip()} if os.path.isfile(lp) else set()
    mtime = os.path.getmtime(os.path.join(SWARM, "STATUS.tsv"))
    for p in status:
        if p[2] == "-" or p[1] not in RUN_LANE: continue
        lane = RUN_LANE[p[1]]; id_lane.setdefault(p[2], lane); branch_lane[f"lane/{p[2]}-swarm"] = lane
        if not done_state(p): continue
        n, sha = receipt_commits(p)
        log = os.path.join(SWARM, "out", p[6]) if len(p) > 6 else ""
        day = datetime.datetime.fromtimestamp(os.path.getmtime(log) if log and os.path.isfile(log) else mtime, datetime.timezone.utc).date().isoformat()
        a = acc[(lane, week_of(day))]; a["runs"] += 1
        if n > 0:
            if sha: sha_lane[sha] = lane
            a["runs_with_commit"] += 1; a["branches"] += 1
            if f"lane/{p[2]}-swarm" in landed: a["branches_landed"] += 1
        else: a["no_commit"] += 1
def swarm_commits(status, sha_lane):
    seen = set()
    for p in status:
        if p[2] == "-" or p[1] not in RUN_LANE or not done_state(p): continue
        n, sha = receipt_commits(p)
        if not n or p[2] in seen: continue
        seen.add(p[2]); lane = RUN_LANE[p[1]]; wt = os.path.join(SWARM, "work", p[2]); got = []
        if os.path.isdir(wt):
            try:
                g = subprocess.run(["git", "-C", wt, "log", "-n", str(n), "--format=%H", "HEAD"], capture_output=True, text=True, timeout=20)
                got = g.stdout.split() if g.returncode == 0 else []
            except subprocess.TimeoutExpired: got = []
        for h in got or [sha]: sha_lane[h[:12]] = lane
def opencode_tokens(acc, db_path, bucket=week_of):
    if not os.path.isfile(db_path): return
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        for model, t0, ti, to, tr, cr, cw, cost in con.execute(
                "select model, time_created, tokens_input, tokens_output, tokens_reasoning, tokens_cache_read, tokens_cache_write, cost from session"):
            try: m = json.loads(model or "{}")
            except Exception: continue
            mid, prov = m.get("id", ""), m.get("providerID", "")
            lane = ("DeepSeek" if mid == "deepseek-v4.1-flash" and prov == "opencode-go" else
                    "DeepSeek free" if mid == "deepseek-v4.1-flash-free" else
                    "HY4 free" if mid == "hy4-flash-free" else
                    "MiMo free" if mid == "mimo-v2.6-flash-free" else
                    "SubQ" if mid.startswith("subq-savant") else None)
            if not lane: continue
            d = datetime.datetime.fromtimestamp((t0 or 0) / 1000, datetime.timezone.utc).date().isoformat()
            if d < START: continue
            a = acc[(lane, bucket(d))]; add(a, "tokens", (ti or 0) + (to or 0) + (tr or 0) + (cr or 0) + (cw or 0)); add(a, "calls", 1); a["tokens_known"] = True
            if cost is not None: add(a, "cost", cost)
    finally: con.close()
def devin_tokens(acc, db_path, bucket=week_of):
    if not os.path.isfile(db_path): return
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try: sessions = con.execute("select id, created_at, metadata from sessions").fetchall()
    except sqlite3.DatabaseError: return
    for sid, t0, meta in sessions:
        d = datetime.datetime.fromtimestamp(t0 or 0, datetime.timezone.utc).date().isoformat()
        if d < START: continue
        a = acc[("Devin", bucket(d))]; add(a, "calls", 1)
        try: msgs = con.execute(
                "select json_extract(chat_message,'$.message_id'), json_extract(chat_message,'$.metadata.metrics.input_tokens'), "
                "json_extract(chat_message,'$.metadata.metrics.output_tokens'), json_extract(chat_message,'$.metadata.metrics.cache_read_tokens'), "
                "json_extract(chat_message,'$.metadata.metrics.cache_creation_tokens') "
                "from message_nodes where session_id=? and chat_message like '%input_tokens%' and json_valid(chat_message)", (sid,)).fetchall()
        except sqlite3.DatabaseError: msgs = []
        tok, seen = 0, set()
        for mid, ti, to, tr, tc in msgs:
            if mid in seen: continue
            seen.add(mid)
            if ti is not None: tok += sum(int(x or 0) for x in (ti, to, tr, tc))
        if tok: add(a, "tokens", tok); a["tokens_known"] = True
        try:
            md = json.loads(meta or "{}"); c = float(md.get("total_credit_cost") or 0) + float(md.get("total_acu_cost") or 0)
            if c > 0: add(a, "cost", c)
        except Exception: pass
    con.close()
def daily_token_files(acc, handoff):
    for r in rows(os.path.join(handoff, "claude_daily_dim.csv")):
        m = r.get("model", "")
        if m == "<synthetic>" or r["date"] < START: continue
        fam = next((f for f in ("haiku", "sonnet", "opus", "fable") if f in m), None)
        if fam:
            a = acc[("Claude " + fam.title(), week_of(r["date"]))]
            add(a, "tokens", sum(int(r.get(k) or 0) for k in ("input", "output", "cache_creation", "cache_read"))); add(a, "calls", int(r.get("records") or 0)); a["tokens_known"] = True
    sessions = defaultdict(int); p = os.path.join(handoff, "codex_daily_split.csv")
    if os.path.isfile(p):
        for r in rows(p):
            if r["date"] >= START: sessions[r["date"]] += int(r.get("sessions") or 0)
    for r in rows(os.path.join(handoff, "codex_daily_corrected.csv")):
        if r["date"] >= START:
            a = acc[("Codex", week_of(r["date"]))]; add(a, "tokens", int(r.get("own_tokens_corrected") or 0)); add(a, "calls", sessions.get(r["date"], 0)); a["tokens_known"] = True
    p = os.path.join(handoff, "grok_requests_daily.csv")
    if os.path.isfile(p):
        for r in rows(p):
            if r["date"] >= START:
                a = acc[("Grok", week_of(r["date"]))]
                add(a, "tokens", int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0)); add(a, "calls", int(r.get("requests") or 0)); a["tokens_known"] = True
    p = os.path.join(HOME, ".gemini/antigravity-cli/conversation_summaries.db")
    if os.path.isfile(p):
        try:
            con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            for (ts,) in con.execute("select last_modified_time from conversation_summaries"):
                d = str(ts)[:10]
                if d >= START: add(acc[("Gemini", week_of(d))], "calls", 1)
            con.close()
        except sqlite3.DatabaseError: pass
def commits_into(acc, commits_csv, sha_lane):
    unattributed = 0
    if not os.path.isfile(commits_csv): return unattributed
    landed_pr = sha_lane.get("_pr_landed", set())
    commit_rows = list(csv.DictReader(open(commits_csv, encoding="utf-8", newline="")))
    all_shas = [r.get("sha", "") for r in commit_rows]
    short_sha = {}
    for k, v in sha_lane.items():
        # 7+ hex chars, and only when exactly one commit starts with it, so a short receipt sha never guesses
        if isinstance(k, str) and 7 <= len(k) < 12 and re.fullmatch(r"[0-9a-f]+", k) and sum(x.startswith(k) for x in all_shas) == 1:
            short_sha.setdefault(len(k), {}).setdefault(k, v)
    for r in commit_rows:
        if r.get("scope") == "third_party" or r.get("is_merge") == "True" or r.get("date_utc", "") < START: continue
        sha = r.get("sha", ""); lane = sha_lane.get(sha) or sha_lane.get(sha[:12])
        if not lane:
            for n, m in sorted(short_sha.items(), reverse=True):
                lane = m.get(sha[:n])
                if lane: break
        lane = lane or lane_of_coauthors(r.get("coauthors", "")) or lane_of_text(r.get("author", ""))
        if not lane: unattributed += 1; continue
        a = acc[(lane, week_of(r["date_utc"]))]; add(a, "produced", 1)
        if r.get("on_main") == "1" or r.get("sha", "") in landed_pr:
            add(a, "landed", 1)
            if classify_commit(r): add(a, "not_quality", 1)
            else: add(a, "quality", 1)
    return unattributed
def prs_into(acc, commits_csv, handoff, id_lane, branch_lane, sha_lane):
    mapping = {}
    mp = os.path.join(handoff, "commits_by_project.csv")
    if os.path.isfile(mp):
        for r in rows(mp):
            if r.get("github_repo"): mapping[r["project"]] = r["github_repo"]
    projects = {r["project"] for r in csv.DictReader(open(commits_csv, encoding="utf-8", newline=""))
                if r.get("scope") != "third_party" and r.get("date_utc", "") >= START} if os.path.isfile(commits_csv) else set()
    repos = sorted({mapping[p] for p in projects if p in mapping})
    def one(repo):
        try:
            p = subprocess.run(["gh", "pr", "list", "-R", repo, "--state", "merged", "--search", "merged:>=" + START,
                                "--limit", "500", "--json", "number,mergedAt,headRefName"], capture_output=True, text=True, timeout=45)
            return [(repo, pr) for pr in (json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else [])]
        except Exception: return []
    with ThreadPoolExecutor(max_workers=4) as pool:
        prs = [x for xs in pool.map(one, repos) for x in xs]
    landed_shas, todo = set(), []
    for repo, pr in prs:
        dt = (pr.get("mergedAt") or "")[:10]
        if dt < START: continue
        head = pr.get("headRefName") or ""
        tid = head[len("lane/"):-len("-swarm")] if head.startswith("lane/") and head.endswith("-swarm") else None
        lane = id_lane.get(tid) if tid else branch_lane.get(head)
        if lane: add(acc[(lane, week_of(dt))], "prs", 1)
        else: todo.append((repo, pr.get("number"), dt))
    cache_path = os.path.join(HOME, ".cache", "delegate_yield_pr_commits.json")
    try: cache = json.load(open(cache_path, encoding="utf-8"))
    except Exception: cache = {}
    def commits_lane(repo, num):
        key = f"{repo}#{num}"
        if key in cache: items = cache[key]
        else:
            try:
                p = subprocess.run(["gh", "api", f"repos/{repo}/pulls/{num}/commits?per_page=100"], capture_output=True, text=True, timeout=45)
                raw = json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None
            except Exception: raw = None
            if raw is None: return None, []
            items = cache[key] = [[(c.get("sha") or "")[:12], (c.get("commit") or {}).get("message") or "",
                                   " ".join((((c.get("commit") or {}).get("author") or {}).get(k) or "") for k in ("name", "email"))] for c in raw]
        lane = None
        for sha, msg, who in items:
            lane = lane or lane_of_coauthors("|".join(re.findall(r"(?im)^\s*co-authored-by:\s*([^<\n]+)", msg))) or lane_of_text(who)
        return lane, [i[0] for i in items]
    with ThreadPoolExecutor(max_workers=8) as pool:
        got = list(pool.map(lambda x: commits_lane(x[0], x[1]), todo))
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        json.dump(cache, open(cache_path, "w", encoding="utf-8"))
    except Exception: pass
    for (repo, num, dt), (lane, shas) in zip(todo, got):
        if not lane: continue
        add(acc[(lane, week_of(dt))], "prs", 1)
        for s in shas: landed_shas.add(s); sha_lane.setdefault(s, lane)
    sha_lane["_pr_landed"] = landed_shas
def rv_stats(status):
    rv = {"land": 0, "drop": 0, "other": 0, "changed": 0, "runs": 0}; rx = re.compile(r"VERDICT\W*?(land|drop)\b(?!\W*\|)", re.I)
    for p in status:
        if not p[2].startswith("rv") or not done_state(p): continue
        rv["runs"] += 1; n, _ = receipt_commits(p)
        if n > 0: rv["changed"] += 1
        log = os.path.join(SWARM, "out", p[6]) if len(p) > 6 else ""; verdict = None
        if log and os.path.isfile(log):
            m = rx.findall(re.sub(r"\x1b\[[0-9;]*m", "", open(log, encoding="utf-8", errors="replace").read()))
            if m: verdict = m[-1].lower()
        rv[verdict or "other"] += 1
    return rv
def finish_row(lane, week, a):
    tok = a["tokens"] if a["tokens_known"] else None; q = a["quality"]
    return {"lane": lane, "week": week, "calls": a["calls"] or a["runs"], "runs": a["runs"], "tokens": tok,
            "cost_usd": round(a["cost"], 4) if a["cost_known"] else None, "commits_produced": a["produced"],
            "commits_landed": a["landed"], "test_or_format_only": a["not_quality"], "quality_landed": q,
            "prs_merged": a["prs"], "no_commit_runs": a["no_commit"],
            "share_runs_with_commit": round(100 * a["runs_with_commit"] / a["runs"], 1) if a["runs"] else None,
            "share_branches_landed": round(100 * a["branches_landed"] / a["branches"], 1) if a["branches"] else (0.0 if a["runs"] else None),
            "tokens_per_landed_commit": round(tok / q) if tok is not None and q else None,
            "tokens_per_merged_pr": round(tok / a["prs"]) if tok is not None and a["prs"] else None,
            "flag": "HIGH TOKENS, NO LANDED WORK" if tok is not None and tok >= 1_000_000 and q == 0 else "", "rank": None}
def fmt(v, kind="num"):
    if v is None: return "not recorded" if kind in ("tokens", "usd") else "n/a"
    return f"{v:,}" if kind in ("tokens", "num") else f"{v:.1f}%" if kind == "pct" else f"${v:,.2f}" if kind == "usd" else str(v)
def table(headings, body, ident=""):
    h = "".join("<th>" + x + "</th>" for x in headings)
    rh = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in body)
    return f'<div class="table-wrap"><table id="{ident}"><thead><tr>{h}</tr></thead><tbody>{rh}</tbody></table></div>'
def main():
    if len(sys.argv) != 7: sys.exit(__doc__)
    out_html, out_json, out_csv, commits_csv, handoff, repo = sys.argv[1:]
    acc, status = defaultdict(blank), status_rows()
    id_lane, branch_lane, sha_lane = {}, {}, {}
    swarm_ledger(acc, status, id_lane, branch_lane, sha_lane); swarm_commits(status, sha_lane)
    opencode_tokens(acc, os.path.join(HOME, ".local/share/opencode/opencode.db"))
    devin_tokens(acc, os.path.join(HOME, ".local/share/devin/cli/sessions.db"))
    daily_token_files(acc, handoff)
    prs_into(acc, commits_csv, handoff, id_lane, branch_lane, sha_lane)
    unattributed = commits_into(acc, commits_csv, sha_lane); rv = rv_stats(status)
    lanes_out, all_a = [], blank()
    for lane in LANES:
        t = blank()
        for (ln, _), a in acc.items():
            if ln != lane: continue
            for k in FIELDS:
                if k == "cost":
                    if a["cost_known"]: t["cost"] = (t["cost"] or 0.0) + a["cost"]; t["cost_known"] = True
                else: t[k] += a[k]
            t["tokens_known"] = t["tokens_known"] or a["tokens_known"]
        for k in FIELDS:
            if k == "cost":
                if t["cost_known"]: all_a["cost"] = (all_a["cost"] or 0.0) + t["cost"]; all_a["cost_known"] = True
            else: all_a[k] += t[k]
        all_a["tokens_known"] = all_a["tokens_known"] or t["tokens_known"]
        lanes_out.append(finish_row(lane, "total", t))
    total_row = finish_row("All lanes", "total", all_a)
    ranked = sorted(lanes_out, key=lambda r: (r["tokens_per_landed_commit"] is None, r["tokens_per_landed_commit"] or 0, r["lane"]))
    for i, r in enumerate(ranked, 1): r["rank"] = i if r["tokens_per_landed_commit"] is not None else None
    weekly = [finish_row(lane, w, a) for (lane, w), a in sorted(acc.items(), key=lambda x: (LANES.index(x[0][0]) if x[0][0] in LANES else 99, x[0][1]))
              if any(a[k] for k in ("calls", "runs", "produced", "landed", "prs")) or a["tokens_known"]]
    with open(out_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, lineterminator="\n"); w.writeheader()
        for r in ranked + weekly + [total_row]: w.writerow({k: ("" if r[k] is None else r[k]) for k in COLS})
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump({"lanes": ranked, "weekly": weekly, "total": total_row, "rv": rv, "unattributed": unattributed}, fh, indent=1); fh.write("\n")
    heads = ["Rank", "Lane", "Calls", "Runs", "Tokens", "Cost", "Commits produced", "Landed", "Test/format only", "Quality landed", "PRs merged", "No-commit runs", "Share runs with commit", "Share branches landed", "Tokens per landed commit", "Tokens per merged PR", "Flag"]
    def cells(r, week=False):
        base = [r["lane"], r["week"]] if week else [r["rank"] if r["rank"] is not None else "n/a", r["lane"]]
        return base + [fmt(r["calls"]), fmt(r["runs"]), fmt(r["tokens"], "tokens"), fmt(r["cost_usd"], "usd"), fmt(r["commits_produced"]),
                       fmt(r["commits_landed"]), fmt(r["test_or_format_only"]), fmt(r["quality_landed"]), fmt(r["prs_merged"]),
                       fmt(r["no_commit_runs"]), fmt(r["share_runs_with_commit"], "pct"), fmt(r["share_branches_landed"], "pct"),
                       fmt(r["tokens_per_landed_commit"]), fmt(r["tokens_per_merged_pr"]), r["flag"] or "n/a"]
    ranked_rows = [cells(r) for r in ranked] + [cells(total_row)]; wheads = ["Lane", "Week"] + heads[2:]; wrows = [cells(r, True) for r in weekly]
    chart = [r for r in ranked if r["tokens_per_landed_commit"] is not None]; mx = max((r["tokens_per_landed_commit"] for r in chart), default=1)
    svg = ['<svg id="delegate-yield-chart" viewBox="0 0 760 %d" role="img" aria-label="Tokens per landed commit by lane"><title>Tokens per landed commit by lane</title>' % (len(chart) * 28 + 8)]
    for i, r in enumerate(chart):
        y, w = 4 + i * 28, max(1, int(560 * r["tokens_per_landed_commit"] / mx))
        svg.append('<text x="0" y="%d" font-size="12" fill="currentColor">%s</text><rect x="170" y="%d" width="%d" height="16" fill="var(--data-claude)"><title>%s: %s tokens per landed commit</title></rect><text x="%d" y="%d" font-size="12" fill="currentColor">%s</text>' % (y + 12, r["lane"], y, w, r["lane"], f"{r['tokens_per_landed_commit']:,}", 176 + w, y + 12, f"{r['tokens_per_landed_commit']:,}"))
    svg.append("</svg>")
    html = ['<h3 id="delegate-yield-title">Delegate yield by lane</h3>', table(heads, ranked_rows, "delegate-yield"), "".join(svg),
            '<h3>Delegate yield by week</h3>', table(wheads, wrows, "delegate-yield-weekly"),
            '<p>Commits map to lanes from swarm branch heads, lane branch names (lane/brief-swarm) and Co-Authored-By trailers.</p>',
            f'<p>{unattributed} commits could not be attributed to a lane.</p>',
            '<p>Landed means on a default branch or in a merged PR. Test-only and formatting-only commits are split out by diff paths.</p>',
            f'<p>RV reviews returned {rv["land"]} land and {rv["drop"]} drop verdicts. Another {rv["other"]} were other. RV runs changed the branch in {rv["changed"]} of {rv["runs"]} runs. That is {round(100 * rv["changed"] / rv["runs"], 1) if rv["runs"] else 0}% of runs.</p>']
    os.makedirs(os.path.dirname(out_html) or ".", exist_ok=True)
    open(out_html, "w", encoding="utf-8").write("\n".join(html) + "\n")
    print(f"wrote {out_csv} ({len(ranked)} lanes, {len(weekly)} lane-weeks)")
if __name__ == "__main__": main()
