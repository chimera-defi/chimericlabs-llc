#!/usr/bin/env python3
"""Lane success table fragment from a LANE_TABLE.md ledger (LANE_TABLE.md OUT.html [OUT.json])."""
import html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import delegate_yield

LANE_NAMES = {
    "deepseek": "DeepSeek V4.1 Flash",
    "devin": "Devin SWE 2.1",
    "savantgo": "Savant Go (SubQ Savant 1.4 via the OpenCode Go plan)",
    "savant": "Savant (same model via OpenCode zen free)",
    "subq": "SubQ",
    "grok": "Grok",
    "free": "OpenCode free",
    "hy4free": "HY4 free",
    "mimofree": "MiMo free",
}
HEADS = ["Lane", "Work done %", "Work median (min)", "Work landed", "Review done %"]
KEYS = ["work_done_pct", "work_median_min", "work_landed", "review_done_pct"]


def parse(text):
    lines = text.splitlines()
    if not lines:
        raise ValueError("empty lane table")
    first = lines[0].strip()
    m = re.search(r"as of\s+(.+?)(?:,|$)", first, re.I)
    as_of = m.group(1).strip() if m else ""
    m = re.search(r"done\s*%\s*=\s*(.+)$", first, re.I)
    definition = m.group(1).strip().rstrip(";.") if m else "ok / (ok + timeouts + fails)"
    rows = []
    for line in lines[1:]:
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", c) for c in cells):
            continue
        if cells and cells[0].lower() == "lane":
            continue
        if len(cells) < 5:
            cells += [""] * (5 - len(cells))
        rows.append(cells[:5])
    return as_of, definition, rows


def shown(v):
    v = (v or "").strip()
    return "\u2013" if v in ("-", "") else v


def json_value(v):
    v = (v or "").strip()
    return None if v in ("-", "") else v


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    in_path, out_html = sys.argv[1], sys.argv[2]
    out_json = sys.argv[3] if len(sys.argv) == 4 else None
    with open(in_path, encoding="utf-8") as fh:
        as_of, definition, rows = parse(fh.read())
    body, out_rows = [], []
    for cells in rows:
        raw = cells[0]
        name = LANE_NAMES.get(raw, raw)
        body.append([html.escape(name, quote=False)] + [html.escape(shown(c), quote=False) for c in cells[1:5]])
        out_rows.append({"lane": raw, "name": name, **{k: json_value(c) for k, c in zip(KEYS, cells[1:5])}})
    caption = html.escape(f"As of {as_of}. Done % = {definition}.", quote=False)
    fragment = "\n".join([delegate_yield.table(HEADS, body, "lane-bench"), f"<p>{caption}</p>"]) + "\n"
    os.makedirs(os.path.dirname(out_html) or ".", exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as fh:
        fh.write(fragment)
    if out_json:
        os.makedirs(os.path.dirname(out_json) or ".", exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump({"as_of": as_of, "done_pct_definition": definition, "rows": out_rows}, fh, indent=1)
            fh.write("\n")
    print(f"wrote {out_html} ({len(rows)} lanes)")


if __name__ == "__main__":
    main()
