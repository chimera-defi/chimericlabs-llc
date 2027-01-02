#!/usr/bin/env python3
"""Provider lane table fragment (LANE_BENCH.tsv DELEGATE_YIELD.csv DAILY_CSV OUT.html [OUT.json])."""
import csv, html, json, math, os, re, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import delegate_yield
from safe_write import check_input, write_text
HEADS = ["Provider", "First use", "Runs", "Ok rate %", "Tokens", "Landed commits", "Tokens per landed commit", "Median run (min)"]
KEYS = ["first_use", "runs", "ok_rate_pct", "tokens", "landed_commits", "tokens_per_landed_commit", "median_run_min"]
CODEX_WINDOW = ("2026-12-12", "2026-12-14")
WINDOW_TEXT = "2026-12-12 to 2026-12-14"
CLAUDE = ["Claude Haiku", "Claude Sonnet", "Claude Opus", "Claude Fable"]
FREE = ["DeepSeek free", "HY4 free", "MiMo free"]

def num(v):
    v = (v or "").strip()
    if not v or v == "-": return None
    try: return float(v)
    except ValueError: raise ValueError(f"not a number: {v!r}") from None

def as_of_for(tsv_path):
    md = os.path.join(os.path.dirname(os.path.abspath(tsv_path)), "LANE_BENCH.md")
    try: text = check_input(md).open(encoding="utf-8").read()
    except OSError: return ""
    m = re.search(r"as of\s+([^;,\n]+)", text, re.I)
    return m.group(1).strip() if m else ""

def read_work(path):
    out = {}
    with check_input(path).open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        # A renamed column must stop the build: read as 0 it published every ok rate as 0.0%.
        missing = [c for c in ("kind", "lane", "starts", "success", "timeouts", "fails", "median_s") if c not in (reader.fieldnames or [])]
        if missing: raise ValueError(f"{path} lacks {', '.join(missing)}")
        for r in reader:
            if (r.get("kind") or "").strip() != "work": continue
            lane = (r.get("lane") or "").strip()
            def count(k):
                s = (r.get(k) or "").strip()
                if s in ("", "-"): return 0
                try: f = float(s)
                except ValueError:
                    raise ValueError(f"{path}: lane {lane!r} field {k} is not a number: {s!r}") from None
                if not math.isfinite(f) or f < 0 or f != int(f):
                    raise ValueError(f"{path}: lane {lane!r} field {k} must be a whole non-negative number, got {s!r}")
                return int(f)
            median_raw = (r.get("median_s") or "").strip()
            try: median = num(median_raw)
            except ValueError:
                raise ValueError(f"{path}: lane {lane!r} field median_s is not a number: {median_raw!r}") from None
            if median is not None and (not math.isfinite(median) or median < 0):
                raise ValueError(f"{path}: lane {lane!r} field median_s must be a non-negative finite number, got {r.get('median_s')!r}")
            ok, timeouts, fails = count("success"), count("timeouts"), count("fails")
            starts_raw = (r.get("starts") or "").strip()
            if starts_raw not in ("", "-") and ok + timeouts + fails > count("starts"):
                raise ValueError(f"{path}: lane {lane!r} outcomes ok+timeouts+fails exceed starts")
            out[lane] = {"starts": count("starts"), "ok": ok, "timeouts": timeouts,
                         "fails": fails, "median_s": median}
    return out

def swarm_group(work, lanes):
    agg = {"ok": 0, "timeouts": 0, "fails": 0, "starts": 0, "medians": []}
    for lane in lanes:
        w = work.get(lane)
        if not w: continue
        for k in ("ok", "timeouts", "fails", "starts"): agg[k] += w[k]
        if w["median_s"] is not None: agg["medians"].append(w["median_s"])
    den = agg["ok"] + agg["timeouts"] + agg["fails"]
    agg["ok_rate"] = 100.0 * agg["ok"] / den if den else None
    agg["median_s"] = statistics.median(agg["medians"]) if agg["medians"] else None
    return agg

def _sum(rows, keep, col):
    vals = [v for r in rows if keep(r) and (v := num(r.get(col))) is not None]
    return sum(vals) if vals else None

def total_sum(rows, lanes, col):
    return _sum(rows, lambda r: (r.get("week") or "").strip() == "total" and (r.get("lane") or "").strip() in lanes, col)

def weekly_sum(rows, lane, weeks, col):
    return _sum(rows, lambda r: (r.get("lane") or "").strip() == lane and (r.get("week") or "").strip() in weeks, col)

def first_use(rows, lanes):
    weeks = []
    for r in rows:
        if (r.get("week") or "").strip() == "total" or (r.get("lane") or "").strip() not in lanes: continue
        if (num(r.get("calls")) or 0) > 0 or (num(r.get("runs")) or 0) > 0:
            if (r.get("week") or "").strip(): weeks.append(r["week"].strip())
    return min(weeks) if weeks else None

def window_sum(daily, col):
    return _sum(daily, lambda r: CODEX_WINDOW[0] <= (r.get("date") or "").strip() <= CODEX_WINDOW[1], col)

def ratio(tokens, landed):
    return None if tokens is None or not landed else round(tokens / landed)

def fmt_int(v): return "n/a" if v is None else f"{round(v):,}"
def fmt_pct(v): return "n/a" if v is None else f"{v:.1f}"

def main():
    if len(sys.argv) not in (5, 6): sys.exit(__doc__)
    tsv_path, dy_path, daily_path, out_html = sys.argv[1:5]
    out_json = sys.argv[5] if len(sys.argv) == 6 else None
    try:
        as_of, work = as_of_for(tsv_path), read_work(tsv_path)
        with check_input(dy_path).open(newline="", encoding="utf-8") as fh: dy = list(csv.DictReader(fh))
        with check_input(daily_path).open(newline="", encoding="utf-8") as fh: daily = list(csv.DictReader(fh))
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"lane_bench: {error}")
    rows = []
    def add(provider, first, runs, ok, tokens, landed, tpl, med, prs=None):
        rows.append(dict(provider=provider, first_use=first, runs=runs, ok_rate_pct=ok, tokens=tokens,
                         landed_commits=landed, tokens_per_landed_commit=tpl,
                         median_run_min=None if med is None else round(med / 60, 1), prs_merged=prs))
    c_tok, c_land = window_sum(daily, "tokens_codex"), window_sum(daily, "commits_landed_codex")
    add("Codex", WINDOW_TEXT, total_sum(dy, ["Codex"], "calls"), None, c_tok, c_land, ratio(c_tok, c_land), None,
        total_sum(dy, ["Codex"], "prs_merged"))
    g_weeks = {"2026-12-07", "2026-12-14"}
    add("Gemini", WINDOW_TEXT, weekly_sum(dy, "Gemini", g_weeks, "calls"), None, None,
        weekly_sum(dy, "Gemini", g_weeks, "commits_landed"), None, None,
        weekly_sum(dy, "Gemini", g_weeks, "prs_merged"))
    for provider, lanes, dy_lanes in (("DeepSeek", ["deepseek"], ["DeepSeek"]),
                                      ("Savant", ["savant", "savantgo", "subq"], ["SubQ"]),
                                      ("Devin", ["devin"], ["Devin"])):
        w = swarm_group(work, lanes)
        t, land = total_sum(dy, dy_lanes, "tokens"), total_sum(dy, dy_lanes, "commits_landed")
        add(provider, first_use(dy, dy_lanes), total_sum(dy, dy_lanes, "runs"), w["ok_rate"], t, land,
            ratio(t, land), w["median_s"], total_sum(dy, dy_lanes, "prs_merged"))
    t, land = total_sum(dy, CLAUDE, "tokens"), total_sum(dy, CLAUDE, "commits_landed")
    add("Claude", first_use(dy, CLAUDE), (total_sum(dy, CLAUDE, "runs") or None), None, t, land, ratio(t, land), None,
        total_sum(dy, CLAUDE, "prs_merged"))
    free_land = total_sum(dy, FREE, "commits_landed")
    if free_land and free_land > 0:
        w = swarm_group(work, ["free", "hy4free", "mimofree"])
        t = total_sum(dy, FREE, "tokens")
        add("OpenCode free", first_use(dy, FREE), total_sum(dy, FREE, "runs"), w["ok_rate"], t, free_land,
            ratio(t, free_land), w["median_s"], total_sum(dy, FREE, "prs_merged"))
    body, out_rows = [], []
    for r in rows:
        cells = [r["provider"], r["first_use"] or "n/a", fmt_int(r["runs"]), fmt_pct(r["ok_rate_pct"]),
                 fmt_int(r["tokens"]), fmt_int(r["landed_commits"]), fmt_int(r["tokens_per_landed_commit"]),
                 "n/a" if r["median_run_min"] is None else f"{r['median_run_min']:.1f}"]
        body.append([html.escape(c, quote=False) for c in cells])
        out_rows.append({"provider": r["provider"], **{k: r[k] for k in KEYS},
                         "window": r["first_use"] if r["provider"] in ("Codex", "Gemini") else None,
                         "prs_merged": r["prs_merged"]})
    # Never name the run lanes: their ids are also bus sender names, which the public leak scan bans.
    caption = (f"As of {as_of}. Ok rate = ok / (ok + timeouts + fails). "
               "Rows run from each provider's own first use to now. "
               "Savant's median run is the median of the three lane medians, not starts-weighted.")
    notes = [
        "Codex: window 2026-12-12 to 2026-12-14 (out at 19:41Z); tokens and landed commits from daily.csv; calls and PRs are whole-lane delegate_yield totals because the 2026-12-07 and 2026-12-14 weekly rows are mixed.",
        "Gemini: window 2026-12-12 to 2026-12-14 (out ~22:0xZ); tokens not measured; calls, landed commits and PRs from the 2026-12-07 and 2026-12-14 weekly rows; Sat-Sun 12-12/12-13 cannot be separated from the 2026-12-07 week.",
    ]
    fragment = "\n".join([delegate_yield.table(HEADS, body, "lane-bench"),
                          f"<p>{html.escape(caption, quote=False)}</p>"] +
                         [f"<p>{html.escape(n, quote=False)}</p>" for n in notes]) + "\n"
    write_text(out_html, fragment)
    if out_json:
        write_text(out_json, json.dumps({"as_of": as_of, "rows": out_rows}, indent=1) + "\n")
    print(f"wrote {out_html} ({len(rows)} providers)")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, OverflowError, csv.Error) as error:
        sys.exit(f"lane_bench: {error}")
