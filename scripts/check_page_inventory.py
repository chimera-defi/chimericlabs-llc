#!/usr/bin/env python3
"""Flag a research page that loses a heading or a whole block between two commits.

Usage: python3 scripts/check_page_inventory.py BASE HEAD [--repo DIR]
A heading gone from a page, or a table/svg/figure count that drops to zero, is a
finding unless the head page links to it by name or keeps most of its words; a
commit line "removes: <what>" waives the headings containing <what>, a block kind
(table, svg, figure), or everything on a page whose path contains <what>.

`live` compares the deployed site with what it held before, kept in a local file:
  python3 scripts/check_page_inventory.py live https://SITE/ --baseline FILE [--render TEXT] [--notify SESSION] [--accept TEXT]
--render loads pages that draw their charts with a script in headless Chrome.
Run it on a timer; it blocks nothing. A removal that was meant is recorded with --accept PATH-TEXT.
"""
import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser

from safe_write import write_text

BLOCKS = ("table", "svg", "figure")
def git(repo, *args):
    run = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if run.returncode:
        sys.exit(f"check_page_inventory: git {' '.join(args[:3])} failed: {run.stderr.strip()[:200]}")
    return run.stdout
def resolves(repo, rev):
    return subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", rev + "^{commit}"],
                          capture_output=True, text=True).returncode == 0
def has(repo, rev, path):
    return subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{rev}:{path}"],
                          capture_output=True).returncode == 0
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


EXACT = ("svg", "img", "table", "figure", "canvas", "video", "iframe")
LOOSE = ("marks", "bars", "tr", "words")  # move with fresh data, so only a drop over a quarter counts
MARKS = ("path", "rect", "circle", "line", "polyline", "polygon")


class Content(Page):
    def __init__(self):
        super().__init__()
        self.n = dict.fromkeys(EXACT + LOOSE, 0)
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag in ("script", "style"):
            self._skip += 1
        key = "marks" if tag in MARKS else tag
        if key in self.n:
            self.n[key] += 1
        if any(re.search(r"(^|[-_])bar([-_]|$)", c) for c in (dict(attrs).get("class") or "").split()):
            self.n["bars"] += 1

    def handle_data(self, data):
        super().handle_data(data)
        if not self._skip:
            self.n["words"] += len(data.split())

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag in ("script", "style"):
            self._skip -= 1


def measure(html):
    page = Content()
    page.feed(html)
    page.close()
    return {**page.n, "titles": sorted(t for t in page.titles if t)}


def losses(old, new):
    """What `new` no longer has that `old` had; `new` is None for a page that is gone."""
    if new is None:
        return ["page gone"]
    out = [f"{k} {old[k]} -> {new[k]}" for k in EXACT if new[k] < old.get(k, 0)]
    out += [f"{k} {old[k]} -> {new[k]}" for k in LOOSE if new[k] < 0.75 * old.get(k, 0)]
    for t in old["titles"]:
        if t not in new["titles"] and not any(words(t) and len(words(t) & words(o)) / len(words(t)) >= 0.6 for o in new["titles"]):
            out.append(f"heading gone: {t}")
    return out


class SameHost(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to the same host, scheme included, so an open redirect cannot send the check elsewhere."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        here, there = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if there.scheme not in ("http", "https") or (there.hostname or "").lower() != (here.hostname or "").lower():
            return None
        port = lambda u: u.port or {"http": 80, "https": 443}[u.scheme]
        if there.scheme != here.scheme:
            if not (here.scheme == "http" and there.scheme == "https") or (there.port not in (None, 443) and there.port != here.port):
                return None
        elif port(there) != port(here):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(SameHost())


def fetch(url):
    """The page text, None when the server says it is not there, or the error."""
    req = urllib.request.Request(url, headers={"User-Agent": "content-check", "Cache-Control": "no-cache"})
    for attempt in (1, 2):
        try:
            with OPENER.open(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return None
            if attempt == 2:
                return e
        except (OSError, http.client.HTTPException) as e:
            if attempt == 2:
                return e


def drawn(url):
    """The page after its scripts have run, from headless Chrome, or an OSError."""
    try:
        probe = OPENER.open(urllib.request.Request(url, headers={"User-Agent": "content-check", "Cache-Control": "no-cache"}), timeout=60)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            return OSError(f"redirects off site: {url}")
        probe = None
    except OSError:
        probe = None
    if probe is not None:
        try:
            final = urllib.parse.urlsplit(probe.geturl())
            here = urllib.parse.urlsplit(url)
            if (final.hostname or "").lower() != (here.hostname or "").lower() or final.port != here.port:
                return OSError(f"redirects off site: {url}")
        finally:
            probe.close()
    try:
        r = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--virtual-time-budget=10000",
                            "--dump-dom", url], capture_output=True, text=True, errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return OSError(str(e))
    return r.stdout if r.returncode == 0 and "<body" in r.stdout else OSError(f"chrome exit {r.returncode}")


def live(argv):
    ap = argparse.ArgumentParser(prog="check_page_inventory.py live")
    ap.add_argument("url")
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--accept", action="append", default=[], help="take today's version of this exact path, e.g. /research/x/")
    ap.add_argument("--render", action="append", default=[], help="run the scripts of pages containing TEXT first")
    ap.add_argument("--notify", help="crss session to tell about a finding seen on two runs in a row")
    a = ap.parse_args(argv)
    if urllib.parse.urlparse(a.url).scheme not in ("http", "https"):
        sys.exit(f"check_page_inventory live: not an http(s) url: {a.url}")
    if a.notify and a.notify.startswith("-"):
        sys.exit(f"check_page_inventory live: not a session name: {a.notify}")
    root = a.url.rstrip("/") + "/"
    try:
        with open(a.baseline) as f:
            state = json.load(f)
    except FileNotFoundError:
        state = {"pages": {}}
    except ValueError as error:
        sys.exit(f"check_page_inventory live: baseline {a.baseline} is not JSON: {error}")
    if not isinstance(state, dict) or not isinstance(state.get("pages"), dict) \
            or not isinstance(state.get("seen", []), list) or not isinstance(state.get("told", []), list):
        sys.exit(f"check_page_inventory live: baseline {a.baseline} has the wrong shape")
    for path, page in state["pages"].items():
        if not isinstance(page, dict) or not isinstance(page.get("titles"), list) or any(k not in page for k in EXACT + LOOSE):
            sys.exit(f"check_page_inventory live: baseline page {path} has the wrong shape")
    pages, seen, told = state["pages"], set(state.get("seen", [])), set(state.get("told", []))
    found = {}
    sitemap = fetch(root + "sitemap.xml")
    listed = re.findall(r"<loc>\s*([^<\s]+)", sitemap) if isinstance(sitemap, str) else []
    if not listed:
        found["/sitemap.xml"] = f"no pages listed: {sitemap}"
    paths = sorted({u[len(root):] for u in listed if u.startswith(root)} | set(pages))
    with ThreadPoolExecutor(6) as pool:
        texts = dict(zip(paths, pool.map(lambda p: fetch(root + p), paths)))
    for path, text in texts.items():  # one browser at a time: the host is shared
        if isinstance(text, str) and any(t in "/" + path for t in a.render):
            texts[path] = drawn(root + path)
    for path, text in texts.items():
        name = "/" + path
        if isinstance(text, Exception):
            found[name] = f"could not check: {text}"
            continue
        new = measure(text) if text is not None else None
        old = pages.get(path)
        lost = [] if old is None or name in a.accept else losses(old, new)
        if lost:
            found[name] = "; ".join(lost)
        elif new is None:
            pages.pop(path, None)
        elif old is None or name in a.accept:
            pages[path] = new
        else:  # keep the peak of the loose counts, so small drops add up
            pages[path] = {**new, **{k: max(new[k], old.get(k, 0)) for k in LOOSE}}
    print("\n".join(f"{n}: {t}" for n, t in found.items()))
    print(f"{len(found)} page(s) with findings of {len(paths)} checked")
    state["seen"] = sorted(found)
    told &= set(found)
    due = sorted((set(found) & seen) - told)
    if a.notify and due:
        note = (f"Content check: {len(due)} live page(s) lost content or cannot be checked. Restore, or if meant "
                "run --accept PATH. " + " | ".join(f"{n}: {found[n]}" for n in due[:5]))
        try:
            delivered = subprocess.run(["crss", "send", a.notify, note], timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            delivered = False
        if delivered:
            told |= set(due)  # an undelivered alert is retried next run
    state["told"] = sorted(told)
    write_text(a.baseline, json.dumps(state, indent=0, sort_keys=True))
    sys.exit(1 if found else 0)


def main():
    if sys.argv[1:2] == ["live"]:
        return live(sys.argv[2:])
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args()
    for rev in (a.base, a.head):
        if not resolves(a.repo, rev):
            sys.exit(f"check_page_inventory: not a commit: {rev}")
    # A page added since the base has nothing to lose.
    changed = [p for p in git(a.repo, "diff", "--name-only", "--diff-filter=a", "-z", a.base, a.head, "--", "research").split("\0") if p.endswith("/index.html")]
    waived = [m.strip().lower() for m in re.findall(r"removes:\s*(.+)", git(a.repo, "log", "--format=%B", f"{a.base}..{a.head}"))]
    out = []
    for path in changed:
        if not has(a.repo, a.base, path):
            continue  # added since the base has nothing to lose
        base = parse(a.repo, a.base, path)
        head = parse(a.repo, a.head, path) if has(a.repo, a.head, path) else Page()  # a page that is gone loses everything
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
