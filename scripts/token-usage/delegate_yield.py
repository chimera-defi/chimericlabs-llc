#!/usr/bin/env python3
"""Delegate yield per lane and week: tokens against landed quality work (OUT_HTML OUT_JSON OUT_CSV COMMITS_CSV HANDOFF_DIR REPO)."""
import csv, datetime, html, io, json, os, re, sqlite3, subprocess, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import swarm_window as sw
from safe_write import check_input, sqlite_uri, write_text
HOME = os.path.expanduser("~")
SWARM = os.environ.get("SWARM_DIR", "/home/agents/.sessions/launcher-ledger/swarm")
LANES = ["DeepSeek", "DeepSeek free", "HY4 free", "MiMo free", "Codex", "Gemini", "Grok", "Devin", "SubQ", "Claude Haiku", "Claude Sonnet", "Claude Opus", "Claude Fable"]
RUN_LANE = {"deepseek": "DeepSeek", "free": "DeepSeek free", "hy4free": "HY4 free", "mimofree": "MiMo free", "savant": "SubQ", "savantgo": "SubQ", "subq": "SubQ", "devin": "Devin", "grok": "Grok"}
START = "2026-05-24"
BULK_FILES = 100
FIELDS = ["calls", "runs", "tokens", "cost", "produced", "landed", "code_added", "not_quality", "quality", "prs", "no_commit", "runs_with_commit", "branches", "branches_landed"]
COLS = ["lane", "model", "week", "calls", "runs", "tokens", "cost_usd", "commits_produced", "commits_landed", "code_added", "test_or_format_only", "quality_landed", "prs_merged", "no_commit_runs", "share_runs_with_commit", "share_branches_landed", "tokens_per_landed_commit", "tokens_per_merged_pr", "flag", "rank", "swarm_commits", "unattributed_swarm_commits", "unattributed_share"]
MODEL_LABELS = {
    "deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
    "deepseek v4.1 flash": "DeepSeek V4.1 Flash",
    "deepseek-v4.1-flash-free": "DeepSeek V4.1 Flash Free",
    "deepseek v4.1 flash free": "DeepSeek V4.1 Flash Free",
    "hy4-flash-free": "Hy4 Flash Free",
    "hy4 flash free": "Hy4 Flash Free",
    "hy4-flash": "Hy4 Flash",
    "hy4 flash": "Hy4 Flash",
    "mimo-v2.6-flash-free": "MiMo V2.6 Flash Free",
    "mimo v2.6 flash free": "MiMo V2.6 Flash Free",
    "mimo-v2.6-flash": "MiMo V2.6 Flash",
    "mimo v2.6 flash": "MiMo V2.6 Flash",
    "subq-savant-1.4-free": "SubQ Savant 1.4",
    "subq savant 1.4 free": "SubQ Savant 1.4",
    "gpt-6.3-astra": "GPT-6.3 Astra",
    "codex gpt-6.3-astra": "GPT-6.3 Astra",
    "codex gpt-6.3 astra": "GPT-6.3 Astra",
    "gpt-6.3 astra": "GPT-6.3 Astra",
    "gpt 6.3 astra": "GPT-6.3 Astra",
    "gpt-6": "GPT-6",
    "codex gpt-6": "GPT-6",
    "gpt-6 (codex)": "GPT-6",
    "swe-2-1": "Devin SWE 2.1",
    "swe-2-1-low": "Devin SWE 2.1 Low",
    "swe-2-1-medium": "Devin SWE 2.1 Medium",
    "swe-2-1-high": "Devin SWE 2.1 High",
    "swe-2-1-xhigh": "Devin SWE 2.1 XHigh",
    "swe-2-1-max": "Devin SWE 2.1 Max",
    "swe-1-6-fast": "Devin SWE 1.6 Fast",
    "swe-1-6-slow": "Devin SWE 1.6 Slow",
    "swe-2-flash-medium": "Devin SWE 2 Flash Medium",
}
FORMAT_RX = re.compile(r"^(?:style(?:\([^)]*\))?!?:\s|(?:reformat|format(?:ting)?|whitespace)\b)|\b(?:reformat|formatting|whitespace)[ -]*(?:only|cleanup|clean-up|pass)\b", re.I)
def rows(path):
    with check_input(path).open(encoding="utf-8", newline="") as fh: return list(csv.DictReader(fh))
def _rows_if(path): return rows(path) if os.path.isfile(path) else []
def _sqlite_rows(path, sql):
    if not os.path.isfile(path): return []
    try:
        con = sqlite3.connect(sqlite_uri(path), uri=True)
        try: return con.execute(sql).fetchall()
        finally: con.close()
    except sqlite3.DatabaseError: return []
def telemetry_db(): return os.environ.get("SWARM_TELEMETRY_DB") or os.path.join(SWARM, "telemetry.db")
def _utc_day(value):
    s = str(value or "").strip()
    if not s: return ""
    if re.fullmatch(r"\d{10}|\d{13}", s):
        return datetime.datetime.fromtimestamp(int(s) / (1000 if len(s) == 13 else 1), datetime.timezone.utc).date().isoformat()
    if len(s) == 10:
        return datetime.date.fromisoformat(s).isoformat()
    dt = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None: dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).date().isoformat()
def week_of(day):
    d = datetime.date.fromisoformat(_utc_day(day)); return (d - datetime.timedelta(days=d.weekday())).isoformat()
def blank(): return dict.fromkeys(FIELDS, 0) | {"cost": None, "tokens_known": False, "cost_known": False, "calls_known": False}
def add(dst, f, v):
    if f == "cost":
        if v is not None: dst["cost"] = (dst["cost"] or 0.0) + float(v); dst["cost_known"] = True
    else:
        dst[f] += v
        if f == "calls": dst["calls_known"] = True
def _pct(num, den, digits=1): return round(100 * num / den, digits) if den else None
def _per(tok, n): return round(tok / n) if tok is not None and n else None
def _token_key(lane, model, day, by_model, bucket):
    return (lane, model, bucket(day)) if by_model else (lane, bucket(day))
def _out_log(p):
    path = _child(os.path.join(SWARM, "out"), p[6]) if len(p) > 6 else ""
    if path:
        try: path = os.fspath(check_input(path))
        except ValueError: return ""
    return path
def _run_lane(p): return None if p[2] == "-" else RUN_LANE.get(p[1])
def _load_json(path):
    try:
        with check_input(path).open(encoding="utf-8") as fh: return json.load(fh)
    except Exception: return {}
def _write_json(path, obj):
    try: write_text(path, json.dumps(obj))
    except Exception: pass
def _d(v): return {} if v is None else v
# Many providers serve DeepSeek V4.1 Flash, each with its own spelling. Fireworks jobs run it too and sign their commits "Fireworks Auto".
DEEPSEEK_FLASH = re.compile(r"deepseek[ -]v?4[.p-]1[ -]flash|\bfireworks[ /]auto\b", re.I)
def deepseek_model(text):
    if not DEEPSEEK_FLASH.search(text or ""): return None
    return "DeepSeek V4.1 Flash Free" if re.search(r"\bfree\b", text, re.I) else "DeepSeek V4.1 Flash"
def lane_of_text(text):
    t = (text or "").lower()
    for pat, lane in ((r"hy4", "HY4 free"), (r"mimo", "MiMo free"), (r"deepseek[^,|]*free", "DeepSeek free"), (r"subq|savant", "SubQ"), (r"deepseek|opencode|fireworks[ /]auto", "DeepSeek"), (r"devin", "Devin"), (r"grok", "Grok"),
                      (r"gemini|hydrogen|neon|antigravity|google", "Gemini"), (r"haiku", "Claude Haiku"), (r"fable", "Claude Fable"),
                      (r"opus", "Claude Opus"), (r"sonnet", "Claude Sonnet"), (r"gpt|codex|astra|openai", "Codex")):
        if re.search(pat, t): return lane
    return None
_SNAPSHOT_ID = re.compile(r"([A-Za-z0-9](?:[\w.-]*[A-Za-z0-9])?)@(\d{8})(?:[-.]\w+)*$")
def _keep_snapshot(word):
    seg = word.rsplit("/", 1)[-1]; m = _SNAPSHOT_ID.fullmatch(seg)
    if not m or ("-" not in m.group(1) and "." not in m.group(1)) or "@" in word[:len(word) - len(seg)]: return None
    day = m.group(2)
    try: datetime.date(int(day[:4]), int(day[4:6]), int(day[6:8]))
    except ValueError: return None
    return word[:len(word) - len(seg)] + m.group(1)
def _clean_name(name):
    n = re.sub(r"<[^>]*>", "", name or "")
    # PR commit authors arrive as "name email": the address never belongs in a model name.
    # Drop every address token, dotless hosts like codex-agent@local included, and keep only the
    # model id of a Vertex-style snapshot id (e.g. claude-3-5-sonnet@20240620) without its at sign.
    kept = []
    for word in n.split():
        if "@" not in word:
            kept.append(word); continue
        rest = _keep_snapshot(word)
        if rest is not None:
            kept.append(rest)
    return re.sub(r"\s+", " ", " ".join(kept)).strip()

_routing_cache = {}

def routing_path():
    return os.environ.get("SWARM_ROUTING") or os.path.join(os.environ.get("CRSS_HOME") or os.path.join(HOME, ".config", "crss"), "routing.json")

def routing_aliases(path=None):
    """Canonical trailer and model-id spellings from swarm routing.json (trailer and trailer_by_model)."""
    p = path or routing_path()
    try:
        with check_input(p).open("rb") as fh:
            raw = fh.read()
    except (OSError, ValueError):
        return {}
    cached = _routing_cache.get(p)
    if cached is not None and cached[0] == raw:
        return cached[1]
    try: data = json.loads(raw)
    except ValueError: return {}
    lanes = data.get("lanes") if isinstance(data, dict) else None
    if not isinstance(lanes, dict): lanes = {}
    out = {}
    def add_name(name, *keys):
        if not isinstance(name, str): return
        label = _clean_name(name)
        # The API lanes share the bare vendor trailer "Claude"; aliasing their ids to it would merge every Claude version.
        if not label or label.lower() == "claude": return
        for k in (label, *keys):
            if isinstance(k, str) and k.strip(): out.setdefault(k.strip().lower(), label)
    for cfg in lanes.values():
        if not isinstance(cfg, dict):
            continue
        by_model = cfg.get("trailer_by_model") if isinstance(cfg.get("trailer_by_model"), dict) else {}
        trailer = cfg.get("trailer")
        add_name(trailer)
        for model_id, value in by_model.items():
            if isinstance(model_id, str):
                add_name(value, model_id, model_id.rsplit("/", 1)[-1])
        model_id = cfg.get("model")
        if isinstance(model_id, str) and model_id.strip():
            value = by_model.get(model_id, trailer)
            add_name(value, model_id, model_id.rsplit("/", 1)[-1])
    _routing_cache[p] = (raw, out)
    return out

def _names(text):
    for part in (text or "").split("|"):
        # a trailer name can combine agents with commas: keep parentheses intact so "(Medium)" stays part of the model name
        buf, depth = "", 0
        for ch in part:
            if ch == "(": depth += 1
            elif ch == ")": depth = max(0, depth - 1)
            if ch == "," and depth == 0:
                if buf.strip(): yield buf.strip()
                buf = ""
            else: buf += ch
        if buf.strip(): yield buf.strip()

def model_of_id(mid):
    m = re.sub(r"\s+", " ", (mid or "").strip())
    if not m: return ""
    if m == "<synthetic>": return m
    if deepseek_model(m): return deepseek_model(m)
    routing = routing_aliases()
    if m.lower() in routing: return routing[m.lower()]
    key = m.rsplit("/", 1)[-1].lower()
    if key in routing: return routing[key]
    if key in MODEL_LABELS: return MODEL_LABELS[key]
    # A minor version may have several digits, but eight digits at the end are the snapshot date.
    cm = re.fullmatch(r"claude-(haiku|sonnet|opus|fable)-(\d+)(?:-(?!\d{8}$)(\d+))?(?:[-@]\d{8})?", key)
    if cm: return f"Claude {cm.group(1).title()} {cm.group(2)}" + (f".{cm.group(3)}" if cm.group(3) else "")
    old = re.fullmatch(r"claude-(\d+)(?:-(\d+))?-(haiku|sonnet|opus|fable)(?:[-@]\d{8})?", key)
    if old: return f"Claude {old.group(3).title()} {old.group(1)}" + (f".{old.group(2)}" if old.group(2) else "")
    dm = re.fullmatch(r"subq[- ]savant(?:[- ]?(\d+)(?:[.-](\d+))?)?(?:[- ]free)?", key)
    if dm:
        return "SubQ Savant" + (f" {dm.group(1)}" + (f".{dm.group(2)}" if dm.group(2) else "") if dm.group(1) else "")
    if key.startswith("swe-"):
        bits = key.split("-")
        if len(bits) >= 3 and bits[1].isdigit() and bits[2].isdigit():
            out = f"Devin SWE {bits[1]}.{bits[2]}"
            if len(bits) > 3: out += " " + " ".join(b.title() if b != "xhigh" else "XHigh" for b in bits[3:])
            return out
        if len(bits) >= 3 and bits[1].isdigit():
            out = f"Devin SWE {bits[1]} " + " ".join(b.title() for b in bits[2:])
            return out
    ds = re.fullmatch(r"deepseek[-_ ]?v?(\d+(?:\.\d+)?)(?:[-_ ](.+))?", key)
    if ds:
        out = f"DeepSeek V{ds.group(1)}"
        if ds.group(2):
            out += " " + " ".join(w[:1].upper() + w[1:].lower() for w in re.split(r"[-_\s]+", ds.group(2)) if w)
        return out
    return _clean_name(m)

def _model_from_name(name):
    n = _clean_name(name)
    if not n: return None
    key = n.lower()
    return deepseek_model(n) or routing_aliases().get(key) or MODEL_LABELS.get(key) or model_of_id(n)

def _attribution(name):
    model = _model_from_name(name)
    lane = lane_of_text(name) or lane_of_text(model)
    return (lane, model) if lane else (None, None)
def attribution_of_coauthors(text):
    for name in _names(text):
        n = _clean_name(name)
        if n and not re.search(r"^(chimera|x|\*\* chimera|\$coauthor|claude)$", n, re.I):
            attr = _attribution(n)
            if attr[0]: return attr
    return None, None
def attribution_of_text(text):
    n = _clean_name(text)
    return _attribution(n) if n else (None, None)

def classify_commit(r):
    parts = {c: int(r.get("added_" + c) or 0) + int(r.get("removed_" + c) or 0) for c in ("src", "test", "doc", "cfg", "other", "noise")}
    if parts["test"] and not any(parts[c] for c in ("src", "doc", "cfg", "other", "noise")): return "test"
    if not parts["test"] and FORMAT_RX.search(r.get("subject") or ""): return "format"
    return ""
def code_lines(r):
    """Added src+test lines of a commit row, 0 for bulk commits (the same code basis build_daily.py counts)."""
    if int(r.get("files") or 0) > BULK_FILES: return 0
    return int(r.get("added_src") or 0) + int(r.get("added_test") or 0)
def _child(base, name):
    if not isinstance(name, str) or not name or name in (".", "..") or "/" in name or "\\" in name or "\0" in name:
        return ""
    return os.path.join(base, name)
def status_rows():
    with check_input(os.path.join(SWARM, "STATUS.tsv")).open(encoding="utf-8") as fh:
        return [line.rstrip("\n").split("\t") for line in fh if len(line.split("\t")) >= 4]
def done_state(p): return p[3] == "ok" or p[3].startswith(("fail", "quota", "rejected"))
def receipt_commits(p):
    m = re.search(r"commits=(\d+)\s+sha=([0-9a-f]+)", p[4] if len(p) > 4 else "")
    return (int(m.group(1)), m.group(2)) if m else (0, "")
def receipt_model(p):
    m = re.search(r"\bmodel=(\S+)", p[4] if len(p) > 4 else "")
    return model_of_id(m.group(1)) if m else ""
def swarm_ledger(acc, status, id_lane, branch_lane, sha_lane, id_model=None, branch_model=None, sha_model=None):
    lp = os.path.join(SWARM, "landed.txt")
    landed = {x.strip() for x in check_input(lp).open(encoding="utf-8") if x.strip()} if os.path.isfile(lp) else set()
    mtime = os.path.getmtime(os.path.join(SWARM, "STATUS.tsv"))
    id_model, branch_model, sha_model = _d(id_model), _d(branch_model), _d(sha_model)
    for p in status:
        lane = _run_lane(p)
        if not lane: continue
        branch = f"lane/{p[2]}-swarm"
        id_lane.setdefault(p[2], lane); branch_lane[branch] = lane
        model = receipt_model(p)
        if model:
            id_model.setdefault(p[2], model); branch_model[branch] = model
        if not done_state(p): continue
        n, sha = receipt_commits(p)
        log = _out_log(p)
        day = datetime.datetime.fromtimestamp(os.path.getmtime(log) if log and os.path.isfile(log) else mtime, datetime.timezone.utc).date().isoformat()
        a = acc[(lane, model, week_of(day))]; a["runs"] += 1
        if n > 0:
            if sha: sha_lane[sha] = lane; sha_model[sha] = model
            a["runs_with_commit"] += 1; a["branches"] += 1
            if branch in landed: a["branches_landed"] += 1
        else: a["no_commit"] += 1
def _worktree_log(job):
    wt, n = job
    if not wt or not os.path.isdir(wt): return []
    try: wt = os.fspath(check_input(wt))
    except ValueError: return []
    try:
        g = subprocess.run(["git", "-C", wt, "log", "-n", str(n), "--format=%H", "HEAD"], capture_output=True, text=True, timeout=20)
        return g.stdout.split() if g.returncode == 0 else []
    except subprocess.TimeoutExpired:
        return []


def swarm_commits(status, sha_lane, sha_model=None):
    seen, pending, jobs = set(), [], []
    sha_model = _d(sha_model)
    for p in status:
        lane = _run_lane(p)
        if not lane or not done_state(p): continue
        n, sha = receipt_commits(p)
        if not n or p[2] in seen: continue
        seen.add(p[2])
        pending.append((sha, lane, receipt_model(p), len(jobs)))
        jobs.append((_child(os.path.join(SWARM, "work"), p[2]), n))
    logs = []
    if jobs:
        # The git reads are independent; apply their results in STATUS order so duplicate shas resolve as before.
        with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
            logs = list(pool.map(_worktree_log, jobs))
    for sha, lane, model, i in pending:
        for h in logs[i] or [sha]:
            sha_lane[h[:12]] = lane; sha_model[h[:12]] = model
def opencode_lane(model_id):
    """Lane of a provider/model id. Every provider counts: the page credits DeepSeek with commits from all of them."""
    ds = deepseek_model(model_id)
    if ds: return "DeepSeek free" if ds.endswith("Free") else "DeepSeek"
    mid = model_id.rsplit("/", 1)[-1]
    return "HY4 free" if mid == "hy4-flash-free" else "MiMo free" if mid == "mimo-v2.6-flash-free" else "SubQ" if mid.startswith("subq-savant") else None
def box_tokens(acc, db_path, host_db, bucket=week_of, by_model=False):
    """Queue jobs that ran on cloud boxes: their sessions never reach this host's opencode database, so read the queue's own counts."""
    on_host = {sid for (sid,) in _sqlite_rows(host_db, "select id from session")}
    for model, t0, ti, to, tr, cr, cw, cost, sids in _sqlite_rows(db_path,
            "select model, coalesce(started, ended), tok_in_fresh, tok_output, tok_reasoning, tok_cache_read, tok_cache_write, cost_usd, session_ids from jobs where where_run='box'"):
        lane, d = opencode_lane(model or ""), _utc_day(t0)
        if not lane or d < START or on_host & set((sids or "").split(",")): continue
        a = acc[_token_key(lane, model_of_id(model), d, by_model, bucket)]; add(a, "calls", 1)
        tok = sum(int(x or 0) for x in (ti, to, tr, cr, cw))
        if tok: add(a, "tokens", tok); a["tokens_known"] = True
        if cost is not None: add(a, "cost", cost)
def opencode_tokens(acc, db_path, bucket=week_of, by_model=False):
    if not os.path.isfile(db_path): return
    con = sqlite3.connect(sqlite_uri(db_path), uri=True)
    try:
        try:
            rows = con.execute(
                "select model, time_created, tokens_input, tokens_output, tokens_reasoning, tokens_cache_read, tokens_cache_write, cost from session").fetchall()
        except sqlite3.DatabaseError:
            return
        for model, t0, ti, to, tr, cr, cw, cost in rows:
            try: m = json.loads(model or "{}")
            except Exception: continue
            mid = f'{m.get("providerID", "")}/{m.get("id", "")}'
            lane = opencode_lane(mid)
            if not lane: continue
            d = datetime.datetime.fromtimestamp((t0 or 0) / 1000, datetime.timezone.utc).date().isoformat()
            if d < START: continue
            key = _token_key(lane, model_of_id(mid), d, by_model, bucket)
            a = acc[key]; add(a, "tokens", (ti or 0) + (to or 0) + (tr or 0) + (cr or 0) + (cw or 0)); add(a, "calls", 1); a["tokens_known"] = True
            if cost is not None: add(a, "cost", cost)
    finally: con.close()
def devin_tokens(acc, db_path, bucket=week_of, by_model=False):
    if not os.path.isfile(db_path): return
    con = sqlite3.connect(sqlite_uri(db_path), uri=True)
    try:
        try: sessions = con.execute("select id, created_at, metadata, model from sessions").fetchall()
        except sqlite3.DatabaseError:
            sessions = [(sid, t0, meta, "") for sid, t0, meta in con.execute("select id, created_at, metadata from sessions").fetchall()]
    except sqlite3.DatabaseError:
        con.close(); return
    seen = set()
    for sid, t0, meta, model in sessions:
        d = datetime.datetime.fromtimestamp(t0 or 0, datetime.timezone.utc).date().isoformat()
        if d < START: continue
        key = _token_key("Devin", model_of_id(model), d, by_model, bucket)
        a = acc[key]; add(a, "calls", 1)
        try: msgs = con.execute(
                "select json_extract(chat_message,'$.message_id'), json_extract(chat_message,'$.metadata.metrics.input_tokens'), "
                "json_extract(chat_message,'$.metadata.metrics.output_tokens'), json_extract(chat_message,'$.metadata.metrics.cache_read_tokens'), "
                "json_extract(chat_message,'$.metadata.metrics.cache_creation_tokens') from message_nodes where session_id=? and chat_message like '%input_tokens%' and json_valid(chat_message)", (sid,)).fetchall()
        except sqlite3.DatabaseError: msgs = []
        tok = 0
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
def daily_token_files(acc, handoff, by_model=False):
    def put(lane, model, day, tokens, calls=None):
        a = acc[_token_key(lane, model, day, by_model, week_of)]
        add(a, "tokens", tokens); a["tokens_known"] = True
        if calls is not None: add(a, "calls", calls)
    for r in rows(os.path.join(handoff, "claude_daily_dim.csv")):
        m, day = r.get("model", ""), _utc_day(r.get("date"))
        if m == "<synthetic>" or day < START: continue
        fam = next((f for f in ("haiku", "sonnet", "opus", "fable") if f in m), None)
        if fam:
            put("Claude " + fam.title(), model_of_id(m), day,
                sum(int(r.get(k) or 0) for k in ("input", "output", "cache_creation", "cache_read")), int(r.get("records") or 0))
    sessions = defaultdict(int)
    for r in _rows_if(os.path.join(handoff, "codex_daily_split.csv")):
        day = _utc_day(r.get("date"))
        if day >= START: sessions[day] += int(r.get("sessions") or 0)
    for r in rows(os.path.join(handoff, "codex_daily_corrected.csv")):
        day = _utc_day(r.get("date"))
        if day >= START:
            put("Codex", "Codex", day, int(r.get("own_tokens_corrected") or 0), sessions[day] if day in sessions else None)
    for r in _rows_if(os.path.join(handoff, "grok_requests_daily.csv")):
        day = _utc_day(r.get("date"))
        if day >= START:
            put("Grok", "Grok", day, int(r.get("prompt_tokens") or 0) + int(r.get("completion_tokens") or 0), int(r.get("requests") or 0))
    for (ts,) in _sqlite_rows(os.path.join(HOME, ".gemini/antigravity-cli/conversation_summaries.db"), "select last_modified_time from conversation_summaries"):
        d = _utc_day(ts)
        if d >= START: add(acc[_token_key("Gemini", "Gemini", d, by_model, week_of)], "calls", 1)
def _git_out(common, args, input_text=None):
    try:
        p = subprocess.run(["git", "--git-dir", common, *args], input=input_text, capture_output=True, text=True, timeout=60)
        return p.stdout if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""

def _common_git_dirs(swarm_dir, repo=None):
    dirs = set()
    def add_gitfile(path):
        try: path = os.fspath(check_input(path))
        except (OSError, ValueError): return
        if os.path.isdir(path): dirs.add(os.path.abspath(path)); return
        if not os.path.isfile(path): return
        try:
            with check_input(path).open(encoding="utf-8") as fh: text = fh.read().strip()
        except (OSError, ValueError): return
        m = re.match(r"gitdir:\s*(.+)$", text)
        if not m: return
        p = os.path.abspath(os.path.join(os.path.dirname(path), m.group(1)))
        mm = re.match(r"(.+?)/worktrees/[^/]+$", p)
        if not mm: return
        # The gitdir target is input too: trust it only when the worktree's own admin file
        # points back at this .git, so a gitfile cannot reroute ref reads to another repo.
        back = os.path.join(p, "gitdir")
        try:
            with check_input(back).open(encoding="utf-8") as fh: want = fh.read().strip()
        except (OSError, ValueError): return
        back_p = want if os.path.isabs(want) else os.path.abspath(os.path.join(p, want))
        try:
            if os.path.realpath(back_p) != os.path.realpath(path): return
        except OSError: return
        dirs.add(mm.group(1))
    if repo: add_gitfile(os.path.join(repo, ".git"))
    work = os.path.join(swarm_dir, "work")
    if os.path.isdir(work):
        try: names = os.listdir(work)
        except OSError: names = []
        for name in names: add_gitfile(os.path.join(work, name, ".git"))
    return sorted(dirs)

def _rev_list_group(job):
    common, positives, negative = job
    return _git_out(common, ["rev-list", *positives, *["^" + h for h in negative]]).split()


def _repo_swarm_branch_shas(common):
    main_refs = ("refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "refs/heads/master")
    refs = _git_out(common, ["for-each-ref", "--format=%(refname)%09%(objectname)",
                             "refs/heads/lane/*-swarm", "refs/remotes/origin/lane/*-swarm", *main_refs])
    tips, main_objects = set(), {}
    for line in refs.splitlines():
        if "\t" not in line: continue
        ref, sha = line.split("\t", 1)
        if ref in main_refs: main_objects[ref] = sha.strip()
        elif not ref.endswith("/HEAD"): tips.add(sha.strip())
    if not tips: return set()
    tops = list(dict.fromkeys(h for h in (main_objects.get(ref) for ref in main_refs) if h))
    main_set, merged_base = set(), {}
    if tops:
        # One log pass is both the main reachability set and the merge parent table.
        for line in _git_out(common, ["log", "--format=%H %P", *tops]).splitlines():
            bits = line.split()
            if not bits: continue
            main_set.add(bits[0])
            if len(bits) == 3: merged_base.setdefault(bits[2], bits[1])
    groups = {}
    for tip in tips:
        base = merged_base.get(tip) if tip in main_set else None
        if tip in main_set and not base: continue
        negative = (base,) if base else tuple(tops) if tops else ()
        groups.setdefault(negative, set()).add(tip)
    jobs = [(common, sorted(positive), negative) for negative, positive in groups.items()]
    commits = set()
    if jobs:
        # Lane rev-list jobs are read-only and independent; their union is the result either way.
        with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
            for got in pool.map(_rev_list_group, jobs): commits.update(got)
    return {h[:12] for h in commits}

def swarm_branch_shas(swarm_dir=None, repo=None):
    swarm_dir = SWARM if swarm_dir is None else swarm_dir
    out = set()
    for common in _common_git_dirs(swarm_dir, repo): out |= _repo_swarm_branch_shas(common)
    return out

def commits_into(acc, commits_csv, sha_lane, sha_model=None, swarm_shas=None, unattributed_weeks=None):
    unattributed = 0
    if not os.path.isfile(commits_csv): return unattributed
    sha_model = _d(sha_model)
    landed_pr = {s[:12] for s in sha_lane.get("_pr_landed", set()) if s}
    unique = {}
    for i, r in enumerate(rows(commits_csv)):
        k = r.get("sha", "") or i
        if k in unique:
            if r.get("on_main") == "1": unique[k]["on_main"] = "1"
        else: unique[k] = r
    commit_rows = list(unique.values())
    all_shas = [r.get("sha", "") for r in commit_rows]
    short_keys = {k: v for k, v in sha_lane.items() if isinstance(k, str) and 7 <= len(k) < 12 and re.fullmatch(r"[0-9a-f]+", k)}
    # Prefix counts turn one uniqueness scan per receipt sha into one pass per prefix length.
    prefix_count = {n: Counter(x[:n] for x in all_shas) for n in {len(k) for k in short_keys}}
    short_sha = {}
    for k, v in short_keys.items():
        # 7+ hex chars, and only when exactly one commit starts with it, so a short receipt sha never guesses
        if prefix_count[len(k)][k] == 1: short_sha.setdefault(len(k), {}).setdefault(k, (v, sha_model.get(k, "")))
    for r in commit_rows:
        day = _utc_day(r.get("date_utc"))
        if r.get("scope") == "third_party" or r.get("is_merge") == "True" or day < START: continue
        sha = r.get("sha", "")
        ledger_lane = sha_lane.get(sha) or sha_lane.get(sha[:12])
        ledger_model = (sha_model.get(sha) or sha_model.get(sha[:12]) or "") if ledger_lane else ""
        if not ledger_lane:
            for n, m in sorted(short_sha.items(), reverse=True):
                hit = m.get(sha[:n])
                if hit: ledger_lane, ledger_model = hit; break
        trailer_lane, trailer_model = attribution_of_coauthors(r.get("coauthors", ""))
        # the swarm ledger sha is ground truth for the lane: workers often copy a repo's Claude co-author line onto their own commits
        if ledger_lane:
            lane, model = ledger_lane, ledger_model
            if not model and trailer_lane == ledger_lane: model = trailer_model or ""
        elif trailer_lane:
            lane, model = trailer_lane, trailer_model
        else:
            lane, model = attribution_of_text(r.get("author", ""))
        if lane and not model:
            al, am = attribution_of_text(r.get("author", ""))
            if al == lane: model = am or ""
        week = week_of(day)
        is_swarm = swarm_shas is not None and (sha[:12] in swarm_shas or sha in swarm_shas)
        if is_swarm and unattributed_weeks is not None:
            w = unattributed_weeks.setdefault(week, {"swarm_commits": 0, "unattributed_commits": 0})
            w["swarm_commits"] += 1
            # a swarm commit counts as unattributed without a ledger sha or trailer, even when the author text names a lane
            if not (ledger_lane or trailer_lane): w["unattributed_commits"] += 1
        if not lane:
            unattributed += 1
            continue
        a = acc[(lane, model, week)]; add(a, "produced", 1)
        if r.get("on_main") == "1" or sha[:12] in landed_pr:
            add(a, "landed", 1); add(a, "code_added", code_lines(r))
            if classify_commit(r): add(a, "not_quality", 1)
            else: add(a, "quality", 1)
    return unattributed
PR_LIST_CACHE_VERSION = 1
PR_LIST_OVERLAP_DAYS = 7


def _cached_pr_list(entry):
    prs = entry.get("prs") if isinstance(entry, dict) else None
    return {str(k): v for k, v in prs.items() if isinstance(v, dict)} if isinstance(prs, dict) else {}


def _pr_list_since(entry):
    try:
        fetched = datetime.datetime.fromisoformat(str(entry.get("fetched_at", "")).replace("Z", "+00:00"))
        if fetched.tzinfo is None: fetched = fetched.replace(tzinfo=datetime.timezone.utc)
        return max(START, (fetched - datetime.timedelta(days=PR_LIST_OVERLAP_DAYS)).astimezone(datetime.timezone.utc).date().isoformat())
    except (AttributeError, TypeError, ValueError):
        return START


REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _safe_repo(repo):
    s = str(repo or "")
    return ".." not in s and bool(REPO_RE.fullmatch(s))


def _search_merged_prs(repo, entry):
    if not _safe_repo(repo):
        return [], None
    cached = _cached_pr_list(entry)
    since = _pr_list_since(entry)
    try:
        p = subprocess.run(["gh", "pr", "list", "-R", repo, "--state", "merged", "--search", "merged:>=" + since,
                            "--limit", "500", "--json", "number,mergedAt,headRefName,headRefOid"], capture_output=True, text=True, timeout=45)
        fresh = json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None
    except Exception:
        fresh = None
    if not isinstance(fresh, list):
        return list(cached.values()), None  # a network or gh failure must not erase the last good list
    merged = dict(cached)
    for pr in fresh:
        if isinstance(pr, dict) and pr.get("number") is not None:
            merged[str(pr["number"])] = pr
    return list(merged.values()), merged


def prs_into(acc, commits_csv, handoff, id_lane, branch_lane, sha_lane, sha_model=None, id_model=None, branch_model=None):
    sha_model, id_model, branch_model = _d(sha_model), _d(id_model), _d(branch_model)
    mp = os.path.join(handoff, "commits_by_project.csv")
    mapping = {r["project"]: r["github_repo"] for r in rows(mp) if r.get("github_repo")} if os.path.isfile(mp) else {}
    commit_rows = rows(commits_csv) if os.path.isfile(commits_csv) else []
    projects = {r["project"] for r in commit_rows if r.get("scope") != "third_party" and _utc_day(r.get("date_utc")) >= START}
    on_main = {r.get("sha", "")[:12] for r in commit_rows if r.get("on_main") == "1"}
    repos = sorted({mapping[p] for p in projects if p in mapping and _safe_repo(mapping[p])})
    list_cache_path = os.path.join(HOME, ".cache", "delegate_yield_pr_list.json")
    list_cache = _load_json(list_cache_path)
    if not isinstance(list_cache, dict):
        list_cache = {}
    if list_cache.get("ver") != PR_LIST_CACHE_VERSION or list_cache.get("start") != START or not isinstance(list_cache.get("repos"), dict):
        list_cache = {"ver": PR_LIST_CACHE_VERSION, "start": START, "repos": {}}
    repo_cache = list_cache["repos"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda repo: (repo, *_search_merged_prs(repo, repo_cache.get(repo) or {})), repos))
    prs = [(repo, pr) for repo, visible, _merged in responses for pr in visible]
    fetched_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    updated = {repo: {"fetched_at": fetched_at, "prs": merged} for repo, _visible, merged in responses if merged is not None}
    repo_cache.update(updated)
    if updated: _write_json(list_cache_path, {"ver": PR_LIST_CACHE_VERSION, "start": START, "repos": repo_cache})
    landed_shas, todo = set(), []
    for repo, pr in prs:
        dt = _utc_day(pr.get("mergedAt") or "")
        if dt < START: continue
        head = pr.get("headRefName") or ""
        tid = head[len("lane/"):-len("-swarm")] if head.startswith("lane/") and head.endswith("-swarm") else None
        lane = id_lane.get(tid) if tid else branch_lane.get(head)
        model = (id_model.get(tid) if tid else branch_model.get(head)) or ""
        if lane:
            add(acc[(lane, model, week_of(dt))], "prs", 1)
            if (pr.get("headRefOid") or "")[:12] in on_main: continue
        todo.append((repo, pr.get("number"), dt, lane, model))
    cache_path = os.path.join(HOME, ".cache", "delegate_yield_pr_commits.json")
    cache = _load_json(cache_path)
    if not isinstance(cache, dict):
        cache = {}
    def commits_lane(repo, num):
        if not _safe_repo(repo) or not re.fullmatch(r"\d{1,10}", str(num or "")):
            return None, None, []
        key = f"{repo}#{num}"
        if key in cache: items = cache[key]
        else:
            try:
                p = subprocess.run(["gh", "api", f"repos/{repo}/pulls/{num}/commits?per_page=100"], capture_output=True, text=True, timeout=45)
                raw = json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None
            except Exception: raw = None
            if raw is None: return None, None, []
            items = cache[key] = [[(c.get("sha") or "")[:12], (c.get("commit") or {}).get("message") or "",
                                   " ".join((((c.get("commit") or {}).get("author") or {}).get(k) or "") for k in ("name", "email"))] for c in raw]
        lane, model = None, None
        for sha, msg, who in items:
            if lane: break
            l, m = attribution_of_coauthors("|".join(re.findall(r"(?im)^\s*co-authored-by:\s*([^<\n]+)", msg)))
            if not l: l, m = attribution_of_text(who)
            if l: lane, model = l, m
        return lane, model, [i[0] for i in items]
    with ThreadPoolExecutor(max_workers=8) as pool:
        got = list(pool.map(lambda x: commits_lane(x[0], x[1]), todo))
    _write_json(cache_path, cache)
    for (repo, num, dt, lane, model), (commit_lane, commit_model, shas) in zip(todo, got):
        missing = not lane
        if missing: lane, model = commit_lane, commit_model
        if lane and missing: add(acc[(lane, model or "", week_of(dt))], "prs", 1)
        for s in filter(None, shas):
            landed_shas.add(s)
            if lane: sha_lane.setdefault(s, lane); sha_model.setdefault(s, model or "")
    sha_lane["_pr_landed"] = landed_shas
def rv_stats(status):
    # skip only the brief's "land | drop" template: a real verdict may use "|" before its reason
    rv = {"land": 0, "drop": 0, "other": 0, "changed": 0, "runs": 0}; rx = re.compile(r"VERDICT\W*?(land|drop)\b(?!\s*\|\s*(?:land|drop)\b)", re.I)
    for p in status:
        if not p[2].startswith("rv") or not done_state(p): continue
        rv["runs"] += 1; n, _ = receipt_commits(p)
        if n > 0: rv["changed"] += 1
        log = _out_log(p); verdict = None
        if log and os.path.isfile(log):
            m = rx.findall(re.sub(r"\x1b\[[0-9;]*m", "", open(log, encoding="utf-8", errors="replace").read()))
            if m: verdict = m[-1].lower()
        rv[verdict or "other"] += 1
    return rv
def finish_row(lane, week, a, model=""):
    tok = a["tokens"] if a["tokens_known"] else None; q = a["quality"]
    raw_calls = a["calls"] if a["calls_known"] else (a["calls"] or a["runs"])
    calls = raw_calls if raw_calls or a["calls_known"] else None
    return {"lane": lane, "model": model, "week": week, "calls": calls, "runs": a["runs"], "tokens": tok,
            "cost_usd": round(a["cost"], 4) if a["cost_known"] else None, "commits_produced": a["produced"],
            "commits_landed": a["landed"], "code_added": a["code_added"], "test_or_format_only": a["not_quality"], "quality_landed": q,
            "prs_merged": a["prs"], "no_commit_runs": a["no_commit"],
            "share_runs_with_commit": _pct(a["runs_with_commit"], a["runs"]),
            "share_branches_landed": _pct(a["branches_landed"], a["branches"]) if a["branches"] else (0.0 if a["runs"] else None),
            "tokens_per_landed_commit": _per(tok, q), "tokens_per_merged_pr": _per(tok, a["prs"]),
            "flag": "HIGH TOKENS, NO LANDED WORK" if tok is not None and tok >= 1_000_000 and q == 0 else "", "rank": None,
            "swarm_commits": None, "unattributed_swarm_commits": None, "unattributed_share": None}
def fmt(v, kind="num"):
    if v is None: return "not recorded" if kind in ("tokens", "usd") else "n/a"
    return f"{v:,}" if kind in ("tokens", "num") else f"{v:.1f}%" if kind == "pct" else f"${v:,.2f}" if kind == "usd" else str(v)
def table(headings, body, ident=""):
    h = "".join("<th>" + html.escape(str(x), quote=False) + "</th>" for x in headings)
    rh = "".join("<tr>" + "".join(f"<td>{html.escape(str(c), quote=False)}</td>" for c in row) + "</tr>" for row in body)
    return f'<div class="table-wrap"><table id="{html.escape(str(ident), quote=True)}"><thead><tr>{h}</tr></thead><tbody>{rh}</tbody></table></div>'
def unattributed_table(rows):
    body = [[r["week"], fmt(r["swarm_commits"]), fmt(r["unattributed_swarm_commits"]), fmt(r["unattributed_share"], "pct")] for r in rows]
    return table(["Week", "Delegated commits", "Unattributed commits", "Unattributed share"], body, "delegate-yield-unattributed")
SWARM_PROVIDER_LANE = {"Devin": "Devin", "Grok": "Grok", "Codex": "Codex", "Savant + SubQ": "SubQ", "Claude API (Haiku)": "Claude Haiku"}
def swarm_lane(r):
    """(lane, model) of a row of research/data/swarm_daily.csv; lane is None when this table has no lane for it."""
    model_id = r["model"]
    if (r["provider"], model_id) == ("Fireworks", "auto"): model_id = "deepseek-v4.1-flash"   # Fireworks Auto is DeepSeek, as for commits
    model = "" if model_id == "not recorded" else model_of_id(model_id)
    lane = SWARM_PROVIDER_LANE.get(r["provider"]) or opencode_lane(model_id)
    if lane == "DeepSeek" and r["billing"] == "free": lane, model = "DeepSeek free", model + " Free"
    return lane, model
def set_costs(out, daily=None):
    """Set cost_usd of each table row from the swarm export, by the cost rule of scripts/swarm_window.py: priced rows only,
    blank when under half of the jobs are priced. Returns the export's (first day, last day), or None without one."""
    daily = sw.table("swarm_daily.csv") if daily is None else daily
    cells = [(*swarm_lane(r), week_of(r["date"]), r) for r in daily]
    for row in out:
        if row["lane"] == "Unattributed": continue
        model = row["model"] or ""
        picked = [r for lane, m, week, r in cells if lane and (row["lane"] == "All lanes" or (lane, m) == (row["lane"], model))
                  and row["week"] in ("total", week)]
        priced = [r for r in picked if r["cost_usd"]]
        known = priced and 2 * sum(int(r["jobs"]) for r in priced) >= sum(int(r["jobs"]) for r in picked)
        row["cost_usd"] = round(sum(float(r["cost_usd"]) for r in priced), 4) if known else None
    return (min(r["date"] for r in daily), max(r["date"] for r in daily)) if daily else None
def cost_heading(span):
    day = lambda iso: f"{int(iso[8:])} {datetime.date.fromisoformat(iso):%b}"
    return f"Run cost, {day(span[0])} to {day(span[1])}" if span else "Cost"
def recost(csv_path, page):
    """Rewrite the cost column of the published delegate_yield.csv and of the two yield tables on the data page."""
    daily = sw.table("swarm_daily.csv")
    if not daily or not os.path.isfile(csv_path): return page
    out = rows(csv_path)
    span = set_costs(out, daily)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLS, lineterminator="\n"); w.writeheader()
    for r in out: w.writerow({k: ("" if r[k] is None else r[k]) for k in COLS})
    write_text(csv_path, buf.getvalue())
    by_key = {(r["lane"], r["model"] or "n/a", r["week"]): r["cost_usd"] for r in out}
    def table_of(ident, key):
        def one(m):
            head = re.sub(r"<th>(?:Cost|Run cost[^<]*|Swarm cost[^<]*)(?=<th>)", lambda _: "<th>" + cost_heading(span), m.group(1))
            body = m.group(2).split("<tr>")
            for i, tr in enumerate(body[1:], 1):
                c = tr.split("<td>")[1:]
                k = key([html.unescape(x) for x in c])
                if k not in by_key: continue
                parts = tr.split("<td>")
                parts[7] = fmt(by_key[k], "usd")
                body[i] = "<td>".join(parts)
            return head + "<tr>".join(body) + m.group(3)
        return lambda text: re.sub(rf'(<table id="{ident}">.*?<tbody>)(.*?)(</table>)', one, text, count=1, flags=re.S)
    page = table_of("delegate-yield", lambda c: (c[1], c[2], "total"))(page)
    return table_of("delegate-yield-weekly", lambda c: (c[0], c[1], c[2]))(page)
def merge_into(dst, a):
    for k in FIELDS:
        if k == "cost": add(dst, "cost", a["cost"] if a["cost_known"] else None)
        elif k == "calls": dst[k] += a[k] if a["calls_known"] else (a[k] or a["runs"])  # a row shows calls or its runs, so a total must add the same value
        else: dst[k] += a[k]
    for k in ("tokens_known", "calls_known"): dst[k] = dst[k] or a[k]
def main():
    if len(sys.argv) != 7: sys.exit(__doc__)
    out_html, out_json, out_csv, commits_csv, handoff, repo = sys.argv[1:]
    acc, status = defaultdict(blank), status_rows()
    id_lane, branch_lane, sha_lane = {}, {}, {}
    id_model, branch_model, sha_model = {}, {}, {}
    swarm_ledger(acc, status, id_lane, branch_lane, sha_lane, id_model, branch_model, sha_model); swarm_commits(status, sha_lane, sha_model)
    host_db = os.path.join(HOME, ".local/share/opencode/opencode.db")
    opencode_tokens(acc, host_db, by_model=True)
    box_tokens(acc, telemetry_db(), host_db, by_model=True)
    devin_tokens(acc, os.path.join(HOME, ".local/share/devin/cli/sessions.db"), by_model=True)
    daily_token_files(acc, handoff, by_model=True)
    prs_into(acc, commits_csv, handoff, id_lane, branch_lane, sha_lane, sha_model, id_model, branch_model)
    unattributed_weeks = {}
    unattributed = commits_into(acc, commits_csv, sha_lane, sha_model, swarm_branch_shas(SWARM, repo), unattributed_weeks); rv = rv_stats(status)
    unattributed_weekly = [{"week": w, "swarm_commits": v["swarm_commits"], "unattributed_swarm_commits": v["unattributed_commits"],
                             "unattributed_share": _pct(v["unattributed_commits"], v["swarm_commits"])}
                            for w, v in sorted(unattributed_weeks.items())]
    totals, models_by_lane = defaultdict(blank), defaultdict(list)
    for (lane, model, _week), a in acc.items(): merge_into(totals[(lane, model)], a)
    for lane, model in totals: models_by_lane[lane].append(model)
    lanes_out, all_a = [], blank()
    for lane in LANES:
        for model in sorted(models_by_lane.get(lane) or [""]):
            t = totals.get((lane, model)) or blank()
            merge_into(all_a, t)
            lanes_out.append(finish_row(lane, "total", t, model))
    total_row = finish_row("All lanes", "total", all_a)
    ranked = sorted(lanes_out, key=lambda r: (r["tokens_per_landed_commit"] is None, r["tokens_per_landed_commit"] or 0, r["lane"], r["model"]))
    for i, r in enumerate(ranked, 1): r["rank"] = i if r["tokens_per_landed_commit"] is not None else None
    weekly = [finish_row(lane, w, a, model) for (lane, model, w), a in sorted(acc.items(), key=lambda x: (LANES.index(x[0][0]) if x[0][0] in LANES else 99, x[0][1], x[0][2]))
              if any(a[k] for k in ("calls", "runs", "produced", "landed", "prs")) or a["tokens_known"]]
    unattributed_rows = [dict.fromkeys(COLS, None) | {
        "lane": "Unattributed", "model": "", "week": r["week"], "swarm_commits": r["swarm_commits"],
        "unattributed_swarm_commits": r["unattributed_swarm_commits"], "unattributed_share": r["unattributed_share"]}
        for r in unattributed_weekly]
    span = set_costs(ranked + weekly + [total_row])
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLS, lineterminator="\n"); w.writeheader()
    for r in ranked + weekly + unattributed_rows + [total_row]: w.writerow({k: ("" if r[k] is None else r[k]) for k in COLS})
    write_text(out_csv, buf.getvalue())
    jbuf = io.StringIO()
    json.dump({"lanes": ranked, "weekly": weekly, "total": total_row, "rv": rv, "unattributed": unattributed,
               "unattributed_weekly": unattributed_weekly}, jbuf, indent=1); jbuf.write("\n")
    write_text(out_json, jbuf.getvalue())
    heads = ["Rank", "Lane", "Model", "Calls", "Runs", "Tokens", cost_heading(span), "Commits produced", "Landed", "Lines added", "Test/format only", "Quality landed", "PRs merged", "No-commit runs", "Share runs with commit", "Share branches landed", "Tokens per quality-landed commit", "Tokens per merged PR", "Flag"]
    def cells(r, week=False):
        base = [r["lane"], r["model"] or "n/a", r["week"]] if week else [r["rank"] if r["rank"] is not None else "n/a", r["lane"], r["model"] or "n/a"]
        return base + [fmt(r["calls"]), fmt(r["runs"]), fmt(r["tokens"], "tokens"), fmt(r["cost_usd"], "usd"), fmt(r["commits_produced"]),
                       fmt(r["commits_landed"]), fmt(r["code_added"]), fmt(r["test_or_format_only"]), fmt(r["quality_landed"]), fmt(r["prs_merged"]),
                       fmt(r["no_commit_runs"]), fmt(r["share_runs_with_commit"], "pct"), fmt(r["share_branches_landed"], "pct"),
                       fmt(r["tokens_per_landed_commit"]), fmt(r["tokens_per_merged_pr"]), r["flag"] or "n/a"]
    ranked_rows = [cells(r) for r in ranked] + [cells(total_row)]; wheads = ["Lane", "Model", "Week"] + heads[3:]; wrows = [cells(r, True) for r in weekly]
    chart = [r for r in ranked if r["tokens_per_landed_commit"] is not None]; mx = max((r["tokens_per_landed_commit"] for r in chart), default=0) or 1
    # no viewBox: percent widths, so text keeps its CSS size on phones
    svg = ['<svg id="delegate-yield-chart" width="100%%" style="height:%dpx" role="img" aria-label="Tokens per quality-landed commit by lane"><title>Tokens per quality-landed commit by lane</title>' % (len(chart) * 38)]
    def label(r): return r["lane"] + (f" \u00b7 {r['model']}" if r["model"] else "")
    for i, r in enumerate(chart):
        y, w = i * 38, min(max(.3, 70 * r["tokens_per_landed_commit"] / mx), 65); lab = html.escape(label(r), quote=True)
        svg.append('<text x="0" y="%d" font-size="12" fill="currentColor">%s</text><rect x="0" y="%d" width="%.2f%%" height="14" fill="var(--data-claude)"><title>%s: %s tokens per quality-landed commit</title></rect><text x="%.2f%%" dx="6" y="%d" font-size="12" fill="currentColor">%s</text>' % (y + 12, lab, y + 17, w, lab, f"{r['tokens_per_landed_commit']:,}", w, y + 29, f"{r['tokens_per_landed_commit']:,}"))
    svg.append("</svg>")
    parts = ['<h3 id="delegate-yield-title">Delegate yield by lane</h3>', table(heads, ranked_rows, "delegate-yield"), "".join(svg),
            '<h3>Delegate yield by week</h3>', table(wheads, wrows, "delegate-yield-weekly"),
            '<h3>Unattributed delegated commits by week</h3>', unattributed_table(unattributed_weekly),
            '<p>Share of delegated commits without a ledger SHA or trailer.</p>',
            '<p>Commits map to lanes from lane branch heads, lane branch names (lane/brief-swarm) and Co-Authored-By trailers. The model version comes from the canonical trailer or the run\'s STATUS model field.</p>',
            f'<p>{unattributed} commits could not be attributed to a lane.</p>',
            '<p>Landed means on a default branch or in a merged PR. Test-only and formatting-only commits are split out by diff paths.</p>',
            f'<p>RV reviews returned {rv["land"]} land and {rv["drop"]} drop verdicts. Another {rv["other"]} were other. RV runs changed the branch in {rv["changed"]} of {rv["runs"]} runs. That is {fmt(_pct(rv["changed"], rv["runs"]), "pct")} of runs.</p>']
    write_text(out_html, "\n".join(parts) + "\n")
    print(f"wrote {out_csv} ({len(ranked)} lane-models, {len(weekly)} lane-model-weeks)")
if __name__ == "__main__":
    try: main()
    except (OSError, ValueError, csv.Error) as error: sys.exit(f"delegate_yield: {error}")
