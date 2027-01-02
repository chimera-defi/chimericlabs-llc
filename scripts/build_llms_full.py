#!/usr/bin/env python3
"""Build llms-full.txt from the built research pages, one entry per page.

Usage: python3 scripts/build_llms_full.py SITE_DIR [--base URL]

Pages come from found.py's own page reading (indexable, so "Moved:" stubs and games/play are skipped).
Each entry is the page title, its URL and the readable body text: nav, share bars, scripts and the footer
are dropped, and tables become plain rows.
"""
import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import found  # noqa: E402
from share import BAR, write_inside  # noqa: E402

DROP = {"script", "style", "noscript", "svg", "iframe", "nav", "footer", "head", "template", "form"}
LEVEL = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr"}


class Text(HTMLParser):
    """Readable body text: block tags break lines, tables become plain rows."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.stack = []          # (tag, drop) pairs still open
        self.cells = None        # cells of the row being read
        self.cell = None         # text of the cell being read
        self.buffer = []         # inline text of the current block
        self.prefix = ""         # "- " for a list item, "# " marks for a heading
        self.closed = False      # an element just ended
        self.pre = False         # preformatted text keeps its own line breaks

    # -- helpers ---------------------------------------------------------
    def drop(self):
        return any(d for _, d in self.stack)

    def flush(self):
        text = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
        self.buffer = []
        if text:
            self.out.append(text)
        return text

    def line(self, prefix=""):
        text = self.flush()
        if text:
            self.out.append(prefix + text)

    def newline(self):
        if self.out and not self.out[-1].endswith("\n"):
            self.out.append("\n")

    # -- parser ----------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").lower().split()
        href = (a.get("href") or "").lower()
        drop = tag in DROP or (tag == "div" and "share" in classes) or \
            (tag == "header" and "site-header" in classes) or tag in ("img", "input", "button") or \
            (tag == "a" and ("skip" in classes or href.startswith("https://x.com/intent/post")))
        if tag not in VOID:
            self.stack.append((tag, drop))
        if self.drop():
            return
        if tag == "tr":
            self.cells = []
            self.newline()
        elif tag in ("td", "th"):
            self.cell = []
        elif tag == "br":
            self.newline()
        elif tag == "pre":
            self.flush()
            self.newline()
            self.pre = True
        elif tag in LEVEL:
            self.prefix = "#" * LEVEL[tag] + " "
        elif tag == "li":
            self.prefix = "- "

    def handle_endtag(self, tag):
        self.closed = True
        if not self.stack:
            return
        if self.stack[-1][0] == tag:
            open_tag, drop = self.stack.pop()
        else:
            open_tag, drop = self.stack[-1]
        if self.drop():
            return
        if tag == "pre":
            text = "".join(self.buffer).removeprefix("\n").rstrip()
            self.buffer = []
            if text:
                self.out.append(text)
            self.pre = False
            self.newline()
            return
        if tag == "tr" and self.cells is not None:
            self.newline()
            self.out.append(" | ".join(self.cells) + "\n")
            self.cells = None
            return
        if tag in ("td", "th") and self.cell is not None:
            text = re.sub(r"\s+", " ", "".join(self.cell)).strip()
            self.cell = None
            if self.cells is not None:
                self.cells.append(text)
            return
        if tag in LEVEL:
            text = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
            self.buffer = []
            if text:
                self.out.append(self.prefix + text)
            self.prefix = ""
            self.newline()
            return
        if tag == "li":
            text = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
            self.buffer = []
            if text:
                self.out.append("- " + text)
            self.newline()
            return
        if tag in ("p", "div", "section", "blockquote", "figure", "figcaption", "caption", "details",
                   "summary", "ul", "ol", "table", "thead", "tbody", "article", "main", "header",
                   "aside", "pre", "dl", "dt", "dd", "hgroup"):
            self.flush()
            self.newline()
        if tag == "pre":
            self.newline()

    def handle_data(self, data):
        if self.drop():
            return
        into = self.cell if self.cell is not None else self.buffer
        # labels set apart only by CSS ("<b>Step 1 of 8</b>What was claimed")
        if self.closed and not self.pre and (data[:1].isupper() or data[:1].isdigit()) and into and into[-1][-1:].isalnum():
            into.append(" ")
        self.closed = False
        into.append(data)


def body_text(src):
    src = BAR.sub("", src)  # share bars, video or plain
    p = Text()
    try:
        p.feed(src)
        p.close()
    except Exception:
        pass
    raw = "".join(p.out)
    raw = re.sub(r"[ \t]+\n", "\n", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def page_entry(root, p, src, head, base):
    meta = found.page_meta(head)
    title = meta.headline or p.stem
    url = found.page_url(base, root, p)
    body = body_text(src)
    return f"## {title}\n\n{url}\n\n{body}\n"


def build(site_dir, base):
    root = Path(site_dir).resolve()
    base = base if base.endswith("/") else base + "/"
    entries = []
    seen = set()
    for p, src, head in found.indexable(root):
        url = found.page_url(base, root, p)
        if url in seen:
            continue
        seen.add(url)
        if not url.removeprefix(base).startswith("research/"):
            continue  # the built research pages only
        entries.append(page_entry(root, p, src, head, base))
    out = "\n".join(entries) + "\n"
    target = root / "llms-full.txt"
    if not write_inside(root, target, out):
        raise ValueError(f"refusing to write outside the site root: {target}")
    kb = len(out.encode("utf-8")) / 1024
    print(f"llms-full.txt: {len(entries)} pages, {kb:.1f} KB")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("site_dir")
    ap.add_argument("--base", default="https://chimericlabs.xyz/")
    args = ap.parse_args()
    try:
        sys.exit(build(args.site_dir, args.base))
    except (OSError, ValueError) as e:
        print(f"build_llms_full: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
