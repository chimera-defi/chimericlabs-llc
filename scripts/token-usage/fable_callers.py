#!/usr/bin/env python3
"""Who talks to Fable, who invokes it, and how. Read-only; aggregates only (no session names, prompts or paths).
usage: python3 -I fable_callers.py OUT.json [--reuse (read OUT.json instead of scanning)] [--merge DATA.json] [--snippet SECTION10.html (needs --merge or --mcp-data DATA.json for the headline counts)]
  OUT.json     writes the traffic block
  --merge      also sets DATA.json["traffic"] = block (run after refresh.sh copies data.json into the repo)
env: CLAUDE_TRANSCRIPTS (default agent-memory live/claude-projects mirror), BUS_DB (default agent-host-chat-control state.sqlite), CODEX_SESSIONS (default ~/.codex/sessions)
Method:
 - A Fable invocation = a Claude transcript file with at least one assistant message whose model contains 'fable'.
   Subagent files (…/subagents/*.jsonl) are runs started through the Agent tool; their parent is <session>.jsonl next to the subagents dir.
   Main files are sessions started by a person, launcher or `claude -p`; entrypoint says which (cli, claude-desktop, sdk-cli).
 - The same count for opus-5-5 and sonnet-5-5 gives the comparison.
 - Bus rows come from coordination_messages (sender, recipient). A recipient whose NAME contains 'fable' is not proof it ran Fable:
   the transcript of such a session is checked for its real model (`named_fable_sessions`).
 - Launch paths other than the Agent tool (CLI flag, session-send, bus post, Agent Host MCP call) are counted from command text in
   Claude and Codex logs only where a command or bus summary names Fable as the model; zero is reported as zero with the window."""
import collections
import datetime
import glob
import html
import json
import os
import re
import shlex
import sqlite3
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from transcript_lines import map_files, text_lines
from safe_write import is_inside, load_json, refuse_symlinked_parent, sqlite_uri, write_text  # noqa: E402

TR = os.environ.get("CLAUDE_TRANSCRIPTS", os.path.expanduser("~/agent-memory/agents/claude/private/live/claude-projects"))
DB = os.environ.get("BUS_DB", os.path.expanduser("~/agent-host-chat-control/state/state.sqlite"))
CX = os.environ.get("CODEX_SESSIONS", os.path.expanduser("~/.codex/sessions"))
ENTRY = {"cli": "CLI session", "claude-desktop": "desktop session", "sdk-cli": "headless claude -p"}
SUBTYPE = {"reviewer": "reviewer subagent", "fable-reviewer": "reviewer subagent", "gpt-relay": "other subagent"}



def jsonl_glob(pattern, base=None):
    found = glob.glob(pattern, recursive=True) + glob.glob(pattern + ".zst", recursive=True)
    if base is not None:
        found = [g for g in found if is_inside(base, g)]
    return sorted({g.removesuffix(".zst") for g in found})


def fam(model):
    m = model if isinstance(model, str) else ""
    if "fable" in m: return "fable"
    if "opus-5-5" in m: return "opus-5-5"
    if "sonnet-5-5" in m: return "sonnet-5-5"
    return None


def _launch_count(d):
    return sum(1 for c in commands(d) if CMD.search(c))


def scan_file(f):
    counts = collections.Counter(); ep = None; win = {}
    launches = 0
    for l in text_lines(f):
        if '"assistant"' not in l and "fable" not in l: continue
        try: d = json.loads(l)
        except Exception: continue
        if not isinstance(d, dict): continue
        if "fable" in l:
            launches += _launch_count(d)
        if '"assistant"' not in l or d.get("type") != "assistant": continue
        m = d.get("message")
        if not isinstance(m, dict): m = {}
        k = fam(m.get("model"))
        if not k: continue
        counts[k] += 1
        ep = d.get("entrypoint") if isinstance(d.get("entrypoint"), str) else ep
        ts = d.get("timestamp")
        ts = ts[:10] if isinstance(ts, str) else ""
        try:
            if ts: datetime.date.fromisoformat(ts)
        except ValueError:
            ts = ""
        if ts:
            a, z = win.get(k, (ts, ts)); win[k] = (min(a, ts), max(z, ts))
    return counts, ep, win, launches


def real(f):
    return f if os.path.exists(f) else f + ".zst"


def _files(root):
    return [f for f in jsonl_glob(root + "/**/*.jsonl", root) if os.path.exists(real(f)) and is_inside(root, real(f))]  # a transcript can be compressed or removed mid-run


def transcripts():
    runs = []; main_model = {}
    launches = 0
    files = _files(TR)
    for f, (counts, ep, win, n) in zip(files, map_files("fable_scan", [real(f) for f in files], scan_file)):
        launches += n
        if not counts: continue
        sub = "/subagents/" in f
        meta = {}
        mf = f[:-6] + ".meta.json"
        if os.path.exists(mf) and not os.path.islink(mf) and is_inside(TR, mf):
            try:
                with open(mf) as fh:
                    meta = json.load(fh)
                if not isinstance(meta, dict):
                    meta = {}
            except Exception: pass
        main_model[f] = counts.most_common(1)[0][0]
        agent = meta.get("agentType")
        runs.append({"f": f, "sub": sub, "counts": counts, "ep": ep, "win": win, "agentType": agent if isinstance(agent, str) else ""})
    return runs, main_model, len(files), launches


def parent_model(main_model, f):
    """Main model of the session whose subagents dir holds f: the session file sits next to the subagents dir."""
    sub = os.path.dirname(f)
    if os.path.basename(sub) != "subagents":
        return main_model.get(f.split("/subagents/")[0] + ".jsonl")
    pardir = os.path.dirname(sub)
    cands = [k for k in main_model if os.path.dirname(k) == pardir]
    if len(cands) == 1:
        return main_model[cands[0]]
    for k in cands:
        if os.path.basename(k) == "session.jsonl":
            return main_model[k]
    return main_model.get(f.split("/subagents/")[0] + ".jsonl")


def summarize(runs, main_model):
    by_model = collections.defaultdict(lambda: {"runs": 0, "messages": 0, "subagent_runs": 0, "main_sessions": 0})
    inv = collections.Counter(); path = collections.Counter(); sub_type = collections.Counter(); weekly = collections.defaultdict(collections.Counter)
    for r in runs:
        for k, n in r["counts"].items():
            b = by_model[k]; b["runs"] += 1; b["messages"] += n; b["subagent_runs" if r["sub"] else "main_sessions"] += 1
            if k in r["win"]:
                try:
                    a0 = datetime.date.fromisoformat(r["win"][k][0])
                except ValueError:
                    continue
                weekly[(a0 - datetime.timedelta(days=a0.weekday())).isoformat()][k] += 1
        if "fable" not in r["counts"]: continue
        if r["sub"]:
            pm = parent_model(main_model, r["f"])
            inv["Claude %s session, via Agent tool" % (pm or "parent not mirrored")] += 1
            path["Agent tool (subagent)"] += 1
            sub_type[SUBTYPE.get(r["agentType"], "model override on %s" % (r["agentType"] if r["agentType"] in ("general-purpose", "workflow-subagent") else "other agent type"))] += 1
        else:
            label = ENTRY.get(r["ep"], "other entrypoint")
            inv["Claude %s started on Fable" % label] += 1
            path[label] += 1
    return by_model, inv, path, sub_type, weekly


def window(runs, k=None):
    spans = [r["win"][m] for r in runs for m in r["win"] if k in (None, m)]
    return (min(a for a, _ in spans), max(z for _, z in spans)) if spans else (None, None)


def klass(name):
    n = name.lower() if isinstance(name, str) else ""
    for key, label in (("chatgpt", "ChatGPT"), ("kepler", "Another consumer"), ("codex", "Codex"), ("wren", "Orchestrator agent"), ("bus-follower", "Bus followers"), ("workflow-checkpoint", "Scheduled jobs"),
                       ("ack-hygiene", "Scheduled jobs"), ("crypto-hype-watch", "Scheduled jobs"), ("bus-stall-watcher", "Scheduled jobs"), ("bus-router", "Bus followers"),
                       ("launcher", "Claude launchers"), ("claude", "Claude sessions"), ("agent-host", "Agent Host"), ("sharpe", "ChatGPT/Codex research roles")):
        if key in n: return label
    return "Other"


def bus():
    refuse_input(DB)
    c = sqlite3.connect(sqlite_uri(DB), uri=True)
    rng = c.execute("select min(substr(created_at,1,10)), max(substr(created_at,1,10)), count(*) from coordination_messages").fetchone()
    sent = collections.Counter(); recv = collections.Counter(); to_fable = collections.Counter(); to_fable_sender = collections.Counter()
    fable_rng = [None, None]
    for s, r, d in c.execute("select sender, recipient, substr(created_at,1,10) from coordination_messages"):
        s = s if isinstance(s, str) else ""
        r = r if isinstance(r, str) else ""
        sent[klass(s)] += 1; recv[klass(r)] += 1
        if "fable" in r.lower():
            to_fable[r] += 1; to_fable_sender[klass(s)] += 1
            if isinstance(d, str) and d:
                fable_rng = [min(filter(None, [fable_rng[0], d])), max(filter(None, [fable_rng[1], d]))]
    named = c.execute("select count(*) from coordination_messages where lower(summary) like '%--model fable%' or lower(summary) like '%model: fable%' or lower(summary) like '%model fable%'").fetchone()[0]
    mcp = c.execute("select min(substr(created_at,1,10)), max(substr(created_at,1,10)) from usage_events").fetchone()
    mcp_posts = c.execute("select count(*) from usage_events where tool='coordination_post' and event_type='request_completed'").fetchone()[0]
    return {"range": rng[:2], "messages": rng[2], "sent": sent, "received": recv, "to_fable_named": sum(to_fable.values()), "to_fable_named_recipients": len(to_fable),
                "to_fable_named_by_sender": to_fable_sender, "to_fable_named_range": fable_rng, "summaries_naming_fable_model": named,
                "mcp_range": mcp, "mcp_post_calls": mcp_posts}, set(to_fable)


def named_fable_models(names, counts_by_path):
    """Real model of sessions whose bus name contains 'fable': match transcript project dirs by name."""
    out = collections.Counter(); seen = set()
    try:
        entries = os.listdir(TR)
    except OSError:
        return out
    for n in names:
        tail = n.replace("claude-", "", 1)
        if tail in ("", "fable"):  # a bare name would match every project whose path has "fable" in it
            continue
        for entry in entries:
            if tail not in entry:
                continue
            d = os.path.join(TR, entry)
            if not os.path.isdir(d) or not is_inside(TR, d):
                continue
            for f in jsonl_glob(d + "/*.jsonl", TR):
                if f in seen or not is_inside(TR, real(f)):
                    continue
                seen.add(f)
                out.update(counts_by_path.get(f, {}))
    return out


class CMD:
    @staticmethod
    def search(cmd):
        """True when a shell segment starts `claude` (or new-session) and passes --model/-m fable."""
        for seg in re.split(r"[;&|\n]+", cmd):
            try: t = shlex.split(seg)
            except ValueError: continue
            if not t or os.path.basename(t[0]) not in ("claude", "new-session"): continue
            for i, w in enumerate(t):
                v = w.split("=", 1)[1] if w.startswith("--model=") else (t[i + 1] if w in ("--model", "-m") and i + 1 < len(t) else "")
                if re.fullmatch(r"(claude-)?fable(-[\w.-]+)?", v): return True
        return False


def commands(d):
    """Shell command strings from one log line: Claude tool_use Bash input, Codex function_call arguments."""
    out = []
    if not isinstance(d, dict): return out
    m = d.get("message")
    if d.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("content"), list):
        for blk in m["content"]:
            if isinstance(blk, dict) and blk.get("type") == "tool_use" and isinstance(blk.get("input"), dict): out.append(str(blk["input"].get("command") or ""))
    p = d.get("payload")
    if isinstance(p, dict) and p.get("type") == "function_call":
        try: a = json.loads(p.get("arguments") or "{}")
        except Exception: a = {}
        if not isinstance(a, dict): a = {}
        c = a.get("cmd") or a.get("command") or ""
        out.append(" ".join(map(str, c)) if isinstance(c, list) else str(c))
    return out


def _launches(p):
    n = 0
    for l in text_lines(p):
        if "fable" not in l: continue
        try: d = json.loads(l)
        except Exception: continue
        n += _launch_count(d)
    return n


def launch_commands(claude):
    """Claude launch counts came from the model scan. Codex needs a separate pass."""
    files = [real(f) for f in _files(CX)]
    codex = sum(map_files("fable_launch_codex", files, _launches))
    return {k: v for k, v in (("claude", claude), ("codex", codex)) if v}


def donut(id_, title, rows, note):
    """Inline SVG donut with legend, hover and focus (scripts/token-usage/chart_hover.html). rows: [[label, n], ...]; slices below 2% fold into Other, which sits last."""
    tot = sum(n for _, n in rows) or 1
    keep = sorted([r for r in rows if r[1] / tot >= 0.02 or len(rows) <= 7], key=lambda r: -r[1]); rest = tot - sum(n for _, n in keep)
    if rest: keep.append(["Other (small)", rest])
    GAP, acc, arcs, lis = 3, 0.0, [], []
    for i, (lab, n) in enumerate(keep):
        L = 1000.0 * n / tot; col = 7 if lab == "Other (small)" else i % 7
        share = "%.1f%%" % (100 * n / tot); name = html.escape(lab, quote=True)
        arcs.append('<circle cx="60" cy="60" r="40" fill="none" stroke="var(--data-model-%d)" stroke-width="22" class="slice" data-i="%d" data-label="%s" data-n="%s" data-share="%s" tabindex="0" role="img" aria-label="%s: %s, %s" pathLength="1000" stroke-dasharray="%d %d" stroke-dashoffset="%d"/>'
                    % (col, i, name, format(n, ","), share, name, format(n, ","), share, max(round(L - GAP), 1), 1000 - max(round(L - GAP), 1), -round(acc)))
        acc += L
        lis.append('<li data-i="%d"><i class="swatch" style="background:var(--data-model-%d)" aria-hidden="true"></i><span>%s</span><span class="donut-n">%s · %s</span></li>' % (i, col, html.escape(lab), format(n, ","), share))
    top = ", ".join("%s %s" % (l, "%.1f%%" % (100 * n / tot)) for l, n in keep[:3])
    return ('<figure class="tr-donut" id="%s"><figcaption><b>%s</b></figcaption><svg viewBox="0 0 120 120" role="group" aria-label="%s, %s in all. Largest: %s."><g transform="rotate(-90 60 60)">%s</g>'
            '<text x="60" y="66" class="tr-total" data-total="%s">%s</text></svg><ol class="donut-legend">%s</ol><small>%s</small></figure>'
            % (id_, title, title, format(tot, ","), html.escape(top, quote=True), "".join(arcs), format(tot, ","), format(tot, ","), "".join(lis), note))


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chart_hover.html")) as f:
    CHART_HOVER = f.read()


def snippet(b, mcp):
    cv = b["coverage"]; fm = b["invocations_by_model"]
    inv = [[l.replace("Claude ", "", 1).replace(" session, via Agent tool", " session, Agent tool").replace(" started on Fable", ", started on Fable"), n] for l, n in b["fable_invokers"]]
    paths = b["fable_paths"]; tf = b["bus_to_fable_named"]
    css = ("<style>.tr-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:20px;margin:10px 0}.tr-donut{margin:0;min-width:0}"
           ".tr-donut svg{width:min(100%,180px);display:block;margin:0 auto 8px}.tr-donut .donut-legend{list-style:none;margin:0;padding:0;display:grid;gap:var(--space-1);font-size:13px}.tr-donut .donut-legend li{display:grid;grid-template-columns:var(--space-4) 1fr auto;gap:var(--space-3);align-items:center;padding:var(--space-1) var(--space-2);border-radius:var(--radius-sm);cursor:pointer}.tr-donut .swatch{width:var(--space-4);height:var(--space-4);border-radius:var(--radius-sm)}.tr-donut .donut-n{font-variant-numeric:tabular-nums;color:var(--ds-muted)}.tr-donut figcaption{margin-bottom:var(--space-2)}.tr-donut small{display:block;margin-top:6px}</style>")
    n = mcp["calls_completed"]
    e = lambda v: html.escape(str(v), quote=False)  # dates come from transcript and bus rows an agent can write
    head = (f'<p id="mcp-headline"><span class="numeric" data-exact="{n}" data-kind="count" title="{n:,}">{n / 1000:.1f}K</span> completed calls, {e(mcp["tools"])} tools, '
            f'{e(mcp["first"])}..{e(mcp["last"])}, three MCPs. {e(mcp["request_failed"])} failed; {e(mcp["transport_failed"])} never reached the tool (connection or timeout). Activity, not tokens.</p>')
    fb = fm.get("fable", {}); ob = fm.get("opus-5-5", {})
    real = dict(tf["real_model_of_those_sessions_messages"])
    # Two numbers per sentence on the page: all messages in those transcripts, then the Fable part (compact, as the page requires).
    kfmt = lambda v: "%.1fK" % (v / 1000) if v >= 1000 else str(v)
    real_txt = kfmt(sum(real.values())) if real else "no matching transcript"
    fable_txt = (", %s from Fable" % kfmt(real["fable"])) if real.get("fable") else ", none from Fable"
    # Short sentences: the page rules allow 15 words and two numbers each. Message totals live in the coverage note.
    find = ('<p id="traffic-finding">Fable ran in %d Claude transcripts. Opus 5.5 ran in %d. %d of the Fable runs (%d%%) were subagents spawned by Claude sessions. '
            '%d%% of those came from sessions whose main model is Opus 5.5. The logs show no Fable run started directly by ChatGPT or Codex. '
            'They message Claude sessions over the bus. What those sessions spawn is the visible start. '
            '%s bus messages went to sessions with “fable” in the name. Those transcripts hold %s assistant messages%s.</p>'
            % (fb.get("runs", 0), ob.get("runs", 0), fb.get("subagent_runs", 0),
               round(100 * fb.get("subagent_runs", 0) / max(fb.get("runs", 1), 1)), round(100 * dict(b["fable_invokers"]).get("Claude opus-5-5 session, via Agent tool", 0) / max(fb.get("subagent_runs", 1), 1)), format(tf["messages"], ","), real_txt, fable_txt))
    cov_vals = [e(v) for v in (cv["transcripts"]["first"], cv["transcripts"]["last"], cv["transcripts"]["fable_first"], cv["transcripts"]["fable_last"],
                              cv["bus"]["first"], cv["bus"]["last"], mcp["first"], mcp["last"])]
    cov = ('<p id="traffic-coverage"><small>Coverage: Claude transcripts %s..%s (Fable seen %s..%s); bus messages %s..%s; MCP calls %s..%s. '
           'Assistant messages: Fable %s, Opus 5.5 %s. Not counted: Fable as advisor (no separate transcript), laptop Claude. '
           'A bus name containing “fable” does not mean the session ran Fable.</small></p>'
           % tuple(cov_vals + [format(fb.get("messages", 0), ","), format(ob.get("messages", 0), ",")]))
    grid = '<div class="tr-grid">%s%s%s%s</div>' % (
        donut("tr-sent", "Bus messages sent, by sender", b["bus"]["sent"], "%s messages in the window." % format(cv["bus"]["messages"], ",")),
        donut("tr-received", "Bus messages received, by recipient", b["bus"]["received"], "Same messages, by recipient group."),
        donut("tr-fable-who", "Fable runs, by who started them", inv, "Parent = the Claude session that spawned the run, by its main model."),
        donut("tr-fable-how", "Fable runs, by path", paths, "No Fable run traced to a bus post, MCP call or session-send. %d shell commands name Fable as the model." % b["other_paths"]["launch_commands_naming_fable"].get("claude", 0)))
    return ('<!-- section 10 snippet; built by scripts/token-usage/fable_callers.py; replace the existing <section id=\"mcp\"> element with this one -->\n'
            + css + CHART_HOVER + '<section class="chart-card" id="mcp">' + head + find + grid + cov + '</section>')


def masked(value):
    if isinstance(value, dict):
        return {k: masked(v) for k, v in value.items() if "kepler" not in str(k).lower()}
    if isinstance(value, list):
        return [masked(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"kepler", "Another consumer", value, flags=re.IGNORECASE)
    return value


SAFE_SENDERS = {"Other", "ChatGPT", "Claude sessions", "Scheduled jobs", "Agent Host", "Codex", "Claude launchers",
                "Another consumer", "Orchestrator agent", "Bus followers", "ChatGPT/Codex research roles"}


def sender_label(name):
    return name if name in SAFE_SENDERS else klass(name)


def mask_senders(block):
    def rows(value):
        if not isinstance(value, list):
            return value
        return [[sender_label(r[0]), *r[1:]] if isinstance(r, list) and r else r for r in value]
    bus = block.get("bus")
    if isinstance(bus, dict):
        for key in ("sent", "received"):
            if key in bus:
                bus[key] = rows(bus[key])
    t = block.get("bus_to_fable_named")
    if isinstance(t, dict) and "by_sender" in t:
        t["by_sender"] = rows(t["by_sender"])
    return block


def build():
    runs, main_model, nfiles, launches = transcripts()
    by_model, inv, path, sub_type, weekly = summarize(runs, main_model)
    w0, w1 = window(runs)
    f0, f1 = window(runs, "fable")
    b, names = bus()
    named = named_fable_models(names, {r["f"]: r["counts"] for r in runs})
    launch = launch_commands(launches)
    ser = lambda c: [[k, v] for k, v in c.most_common()]
    block = {
        "schema": 1, "built": datetime.date.today().isoformat(),
        "coverage": {"transcripts": {"files": nfiles, "first": w0, "last": w1, "fable_first": f0, "fable_last": f1,
                                       "gaps": ["Advisor-tool calls are not separate transcripts, so Fable-as-advisor is not counted.",
                                             "Only transcripts mirrored from this host; laptop Claude not included.",
                                             "Parents of subagents are matched by file layout; unmatched parents are shown as such."]},
                      "bus": {"first": b["range"][0], "last": b["range"][1], "messages": b["messages"]},
                      "mcp": {"first": b["mcp_range"][0], "last": b["mcp_range"][1]}},
        "invocations_by_model": {k: v for k, v in by_model.items()},
        "fable_invokers": ser(inv), "fable_paths": ser(path), "fable_subagent_types": ser(sub_type),
        "weekly_runs": [[w] + [weekly[w].get(k, 0) for k in ("fable", "opus-5-5", "sonnet-5-5")] for w in sorted(weekly)],
        "bus": {"sent": ser(b["sent"]), "received": ser(b["received"])},
        "bus_to_fable_named": {"messages": b["to_fable_named"], "recipients": b["to_fable_named_recipients"], "by_sender": ser(b["to_fable_named_by_sender"]),
                                "first": b["to_fable_named_range"][0], "last": b["to_fable_named_range"][1],
                                "real_model_of_those_sessions_messages": ser(named)},
        "other_paths": {"bus_posts_naming_fable_model": b["summaries_naming_fable_model"], "mcp_post_calls": b["mcp_post_calls"],
                         "launch_commands_naming_fable": dict(launch)},
    }
    return masked(block)


def refuse_input(path):
    try:
        refuse_symlinked_parent(path)
    except ValueError as error:
        raise SystemExit(f"fable_callers: {error}")
    if os.path.islink(path):
        raise SystemExit(f"fable_callers: refusing symlinked input: {path}")
    try:
        st = os.stat(path)
    except OSError:
        return
    if not stat.S_ISREG(st.st_mode):
        raise SystemExit(f"fable_callers: refusing non-regular input: {path}")
    if st.st_nlink > 1:
        raise SystemExit(f"fable_callers: refusing hardlinked input: {path}")


def flag_value(flag):
    i = sys.argv.index(flag)
    return sys.argv[i + 1] if i + 1 < len(sys.argv) else sys.exit(f'fable_callers: {flag} needs a value')

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else sys.exit('usage: fable_callers.py OUT.json [--reuse] [--merge DATA.json] [--snippet SECTION10.html]')
    merge = flag_value("--merge") if "--merge" in sys.argv else None
    if merge:
        refuse_input(merge)
    if ("--reuse" in sys.argv or "--reuse-json" in sys.argv) and os.path.exists(out):
        refuse_input(out)
        block = mask_senders(masked(load_json(out)))  # refresh.sh step 6b: step 5 wrote OUT (this run or, with the weekly gate, this week), do not scan again; --reuse-json is the name #392 used
    else: block = mask_senders(build()); write_text(out, json.dumps(block, indent=1))
    merged = None
    if merge:
        merged = masked(load_json(merge))
        old = merged.get("traffic")
        if isinstance(old, dict) and str(old.get("built") or "") > str(block.get("built") or ""):
            block = mask_senders(masked(old))
    m = None
    if "--snippet" in sys.argv or merge:
        if merge and isinstance(merged.get("mcp"), dict) and isinstance(merged["mcp"].get("summary"), dict):
            m = masked(merged["mcp"]["summary"])
        elif "--snippet" in sys.argv:
            mcp_data = flag_value("--mcp-data") if "--mcp-data" in sys.argv else sys.exit('fable_callers: --snippet needs --merge or --mcp-data DATA.json')
            refuse_input(mcp_data)
            m = masked(load_json(mcp_data)["mcp"]["summary"])
    if m and isinstance(block.get("coverage"), dict):
        block["coverage"]["mcp"] = {"first": m.get("first"), "last": m.get("last")}
    if "--snippet" in sys.argv:
        write_text(flag_value("--snippet"), snippet(block, m))
    if merge:
        merged["traffic"] = block
        write_text(merge, json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
    by_model = block["invocations_by_model"]
    print("fable runs", by_model.get("fable", {}).get("runs"), "opus-5-5 runs", by_model.get("opus-5-5", {}).get("runs"), "->", out)


if __name__ == "__main__":
    main()
