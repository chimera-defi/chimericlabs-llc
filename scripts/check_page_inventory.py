#!/usr/bin/env python3
"""Flag a research page that loses a heading or a whole block between two commits.

Usage: python3 scripts/check_page_inventory.py BASE HEAD [--repo DIR]
A heading gone from a page, or a table/svg/figure count that drops to zero, is a
finding unless the head page links to it by name or keeps most of its words; a
commit line "removes: <what>" waives the headings containing <what>, a block kind
(table, svg, figure), or everything on a page whose path contains <what>.
"""
import argparse
import re
import subprocess
import sys
from html.parser import HTMLParser

BLOCKS = ("table", "svg", "figure")
def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True).stdout
def resolves(repo, rev):
    return subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", rev + "^{commit}"],
                          capture_output=True, text=True).returncode == 0
class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.titles, self.counts, self.links = set(), {b: 0 for b in BLOCKS}, []
        self._h = self._hr = None
        self._hb, self._ab = [], []
    def handle_starttag(self, tag, attrs):
        if tag in self.counts:
            self.counts[tag] += 1
        if tag == "a":
            href = dict(attrs).get("href") or ""
            self._hr, self._ab = (href.strip(), []) if href.strip() else (None, [])
        if tag in ("h2", "h3"):
            self._h, self._hb = tag, []
    def handle_data(self, data):
        (self._hb if self._h else []).append(data)
        if self._hr is not None:
            self._ab.append(data)
    def handle_endtag(self, tag):
        if tag == self._h:
            self.titles.add(norm(" ".join(self._hb)))
            self._h = None
        if tag == "a" and self._hr is not None:
            self.links.append((self._hr, norm(" ".join(self._ab))))
            self._hr = None
def norm(text):
    text = re.sub(r"[\d][\d.,]*", "#", text).replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", " ", text).strip().strip("·-—›»").strip().lower()
def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text) if len(w) > 2}
def parse(repo, rev, path):
    page = Page()
    page.feed(git(repo, "show", f"{rev}:{path}"))
    page.close()
    return page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args()
    for rev in (a.base, a.head):
        if not resolves(a.repo, rev):
            sys.exit(f"check_page_inventory: not a commit: {rev}")
    changed = [p for p in git(a.repo, "diff", "--name-only", a.base, a.head, "--", "research").split() if p.endswith("/index.html")]
    waived = [m.strip().lower() for m in re.findall(r"removes:\s*(.+)", git(a.repo, "log", "--format=%B", f"{a.base}..{a.head}"))]
    out = []
    for path in changed:
        base, head = parse(a.repo, a.base, path), parse(a.repo, a.head, path)
        external = lambda h: h.lower().startswith(("http", "mailto:")) or (h.startswith("//") and h[2:].lower().split("/", 1)[0] not in ("chimericlabs.xyz", "www.chimericlabs.xyz"))
        linked = {norm(t) for h, t in head.links if t and not external(h)}
        gone = sorted(base.titles - head.titles)
        page_waived = any(w in path for w in waived)
        for t in gone:
            keep = words(t) and any(len(words(t) & words(o)) / len(words(t)) >= 0.6 for o in head.titles)
            if t and t not in linked and not page_waived and not keep and not any(w in t for w in waived):
                out.append(f"LOST TITLE {path}: {t}")
        out += [f"LOST BLOCK {path}: {base.counts[b]} {b}(s) -> 0" for b in BLOCKS
                if base.counts[b] and not head.counts[b] and not page_waived and not any(w.startswith(b) for w in waived)]
    print("\n".join(out))
    print(f"{len(out)} finding(s) across {len(changed)} changed page(s)")
    sys.exit(1 if out else 0)
if __name__ == "__main__":
    main()
