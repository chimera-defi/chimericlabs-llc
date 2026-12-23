#!/usr/bin/env python3
"""Fail when a published page cannot be reached by following links from the home page.

Usage: python3 scripts/check_orphans.py SITE_DIR [--report]
SITE_DIR is the built site (CI's _site). A page is any .html file that is a full document (has <html or
<title); fragments that other pages paste in at build time are not pages. --report prints every page with
the pages that link to it.
"""
import argparse
import os
import pathlib
import posixpath
import sys
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

SITE_HOSTS = {"chimericlabs.xyz", "www.chimericlabs.xyz"}
GH_PAGES_PREFIX = "chimera-defi.github.io/chimericlabs-llc"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("a", "area", "link") and a.get("href"):
            if tag != "link" or a.get("rel") in ("alternate", "next", "prev"):
                self.found.append(a["href"])
        if tag in ("iframe", "frame") and a.get("src"):
            self.found.append(a["src"])


class MetaRefresh(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refresh = False

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            self.refresh |= any(
                name.lower() == "http-equiv" and (value or "").strip().lower() == "refresh"
                for name, value in attrs
            )


def has_meta_refresh(text):
    parser = MetaRefresh()
    parser.feed(text)
    parser.close()
    return parser.refresh


def is_page_text(text):
    head = text[:4000]
    if has_meta_refresh(head):
        return False  # redirect stubs need no inbound link
    head = head.lower()
    return "<html" in head or "<title" in head


def inside_root(root, path):
    try:
        pathlib.Path(path).resolve().relative_to(pathlib.Path(root).resolve())
        return True
    except (ValueError, OSError, RuntimeError):
        return False


def is_page(path):
    with open(path, errors="ignore") as f:
        return is_page_text(f.read(4000))


def resolve(root, page, href):
    """Map an href on `page` to a site path like 'research/sha256/index.html', or None if off-site.

    A same-site path is returned even when its file is missing so callers can report broken links;
    None means the href is external, malformed, or points outside the site (a symlink escape).
    """
    if not isinstance(page, str):
        page = page.relative_to(root).as_posix()
    root = os.fspath(root)
    base = "https://chimericlabs.xyz/" + page
    try:
        url = urlsplit(urljoin(base, href.strip()))
    except ValueError:
        return None
    netloc = url.netloc.lower()
    host_path = netloc + url.path
    if netloc in SITE_HOSTS:
        path = url.path
    elif netloc == "chimera-defi.github.io" and host_path.lower().startswith(GH_PAGES_PREFIX):
        rest = url.path[len(GH_PAGES_PREFIX) - len(netloc):]
        if rest and not rest.startswith("/"):
            return None
        path = url.path[len(GH_PAGES_PREFIX) - len(netloc):]
    else:
        return None
    path = unquote(path).lstrip("/")
    if path == "" or path.endswith("/"):
        path += "index.html"
    path = posixpath.normpath(path)
    if path == ".." or path.startswith("../"):
        return None
    target = os.path.join(root, path)
    if os.path.isdir(target) and os.path.exists(os.path.join(target, "index.html")):
        path += "/index.html"
        target = os.path.join(root, path)
    elif not os.path.exists(target) and os.path.exists(os.path.join(root, path, "index.html")):
        path = posixpath.join(path, "index.html")
        target = os.path.join(root, path)
    if not inside_root(root, target):
        return None
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    root = pathlib.Path(args.site).resolve()
    index = root / "index.html"
    if not inside_root(root, index) or not index.is_file():
        print(f"check_orphans: {root}/index.html is missing; cannot walk links from the home page", file=sys.stderr)
        sys.exit(1)
    root_str = os.fspath(root)
    texts, pages = {}, set()
    for p in root.rglob("*.html"):
        if not inside_root(root, p):
            continue
        rel = p.relative_to(root).as_posix()
        try:
            text = p.read_text(errors="ignore")
        except OSError as error:
            print(f"check_orphans: cannot read {rel}: {error}", file=sys.stderr)
            sys.exit(1)
        if is_page_text(text):
            texts[rel] = text
            pages.add(rel)
    linked_from = {p: set() for p in pages}
    broken = []
    seen, queue = {"index.html"}, ["index.html"]
    while queue:
        page = queue.pop()
        parser = Links()
        parser.feed(texts.get(page, ""))
        for href in parser.found:
            target = resolve(root_str, page, href)
            if target is None:
                continue
            if not os.path.exists(os.path.join(root_str, target)):
                broken.append((page, href))
            elif target in pages:
                linked_from[target].add(page)
                if target not in seen:
                    seen.add(target)
                    queue.append(target)
    if args.report:
        for p in sorted(pages):
            print(f"{p}  <-  {', '.join(sorted(linked_from[p])) or '(nothing)'}")
    for page, href in broken:
        print(f"BROKEN: {page} -> {href}")
    orphans = sorted(pages - seen)
    for p in orphans:
        print(f"ORPHAN: /{p} is not reachable from the home page; link it from research.html")
    print(f"{len(seen)} of {len(pages)} pages reachable from the home page")
    sys.exit(1 if orphans or broken else 0)


if __name__ == "__main__":
    main()
