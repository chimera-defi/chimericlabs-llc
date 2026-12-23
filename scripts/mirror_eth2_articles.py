#!/usr/bin/env python3
"""Mirror the four server-rendered eth2-quickstart articles for GitHub Pages."""

import argparse
import http.client
import os
import re
import shutil
import tempfile
import time
from functools import cache
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener

from share import clean_tag
from safe_write import refuse_symlinked_parent


ARTICLES = {
    "ethereum-client-bakeoff": ("Ethereum client bake-off",),
    "bakeoff-results": ("Bake-off results",),
    # The methodology's published title differs from its short card title.
    "how-we-tested-with-claude": ("How", "Bake-off With Claude"),
    "bakeoff-harness": ("The bake-off harness",),
}
# Matches each attribute whole, so text inside another attribute's value is never taken for a URL.
ATTRIBUTE = re.compile(r'''([^\s"'<>/=]+)(?:(\s*=\s*)(?:"([^"]*)"|'([^']*)'|([^\s"'`<>]+)))?''')
URL_NAMES = ("href", "src", "xlink:href", "xlink:src")
CSS_URL = re.compile(r'''url\(\s*(["']?)(/[^\s)"']+)\1\s*\)''', re.IGNORECASE)
MAX_FETCH_BYTES = 8 * 1024 * 1024


def quoted_spans(text):
    spans, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            end = text.find(c, i + 1)
            end = n if end < 0 else end + 1
            spans.append((i, end))
            i = end
        else:
            i += 1
    return spans


def write_asset(path, data):
    """Write fetched bytes atomically, replacing a symlink instead of following it."""
    if path.name in ("", ".", ".."):
        raise ValueError(f"invalid asset name: {path.name!r}")
    refuse_symlinked_parent(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    refuse_symlinked_parent(path)
    fd, tmp = tempfile.mkstemp(prefix=".mirror-", dir=os.fspath(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def same_origin(url, base):
    a, b = urlsplit(url), urlsplit(base)
    return a.scheme.lower() == b.scheme.lower() and a.netloc.lower() == b.netloc.lower()


class OriginError(ValueError):
    pass


class ResponseTooLarge(ValueError):
    pass


class _SameOriginRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not same_origin(newurl, req.full_url):
            raise OriginError(f"Refusing redirect outside the source origin: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = build_opener(_SameOriginRedirect())


def urlopen(url, timeout=60):
    return _OPENER.open(url, timeout=timeout)


def _read_capped(response):
    """Read a response, refusing one larger than MAX_FETCH_BYTES."""
    headers = getattr(response, "headers", None)
    length = headers.get("Content-Length") if headers else None
    try:
        declared = int(length) if length is not None else None
    except ValueError:
        declared = None
    if declared is not None and declared > MAX_FETCH_BYTES:
        raise ResponseTooLarge(f"Response exceeds {MAX_FETCH_BYTES} bytes")
    try:
        data = response.read(MAX_FETCH_BYTES + 1)
    except TypeError:  # a test double that only implements read()
        data = response.read()
    if len(data) > MAX_FETCH_BYTES:
        raise ResponseTooLarge(f"Response exceeds {MAX_FETCH_BYTES} bytes")
    if declared is not None and declared >= 0 and len(data) < declared:
        raise http.client.IncompleteRead(data, declared - len(data))
    return data


@cache
def fetch(url, attempts=3):
    if urlsplit(url).scheme.lower() not in ("http", "https"):
        raise ValueError(f"Refusing to fetch non-http URL: {url}")
    # Retry like the DispatchBench step's curl --retry 3, so a CDN blip
    # doesn't fail the whole Pages deploy.
    for attempt in range(1, attempts + 1):
        try:
            with urlopen(url, timeout=60) as response:
                final = getattr(response, "geturl", lambda: url)()
                if not same_origin(final, url):
                    raise OriginError(f"Refusing redirect outside the source origin: {final}")
                return _read_capped(response)
        except (OriginError, ResponseTooLarge):
            raise
        except (OSError, URLError, ValueError, http.client.HTTPException) as error:
            if attempt == attempts:
                raise ValueError(f"Could not fetch {url}: {error}") from error
            time.sleep(2 * attempt)


def source_url(source, path):
    parts = urlsplit(urljoin(source.rstrip("/") + "/", path))
    if not same_origin(urlunsplit(parts), source):
        raise ValueError(f"Refusing to fetch outside the source origin: {urlunsplit(parts)}")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def shared_css(href, source, origin, assets):
    """Write the stylesheet and its fonts once under assets/ and return its link tag.

    Fonts are copied to our own origin (the upstream server's cross-origin policy
    blocks hotlinking them) instead of being embedded, so the four pages share
    one cached copy rather than each carrying ~1.2 MB of base64.
    """
    if assets.is_symlink():
        raise ValueError(f"refusing to write through symlinked assets dir: {assets}")
    name = Path(urlsplit(href).path).name
    if name in ("", ".", ".."):
        raise ValueError(f"stylesheet has no usable file name: {href}")
    css_url = source_url(source, href)
    css = fetch(css_url).decode("utf-8")

    def replace_url(match):
        path = match[2]
        if path.startswith("//"):
            return match[0]
        filename = Path(urlsplit(path).path).name
        if filename.lower().endswith(".woff2"):
            font = assets / "fonts" / filename
            write_asset(font, fetch(source_url(source, path)))
            return f"url(fonts/{filename})"
        return f"url({match[1]}{origin}{path}{match[1]})"

    write_asset(assets / name, CSS_URL.sub(replace_url, css).encode("utf-8"))
    return f'<link rel="stylesheet" href="../assets/{escape(name, quote=True)}">'


class ArticleMirror(HTMLParser):
    def __init__(self, source, origin, slug, assets):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.assets = assets
        self.origin = origin
        self.slug = slug
        self.output = []
        self.in_main = False
        self.has_main = False
        self.skipping = None
        self.skip_depth = 0
        self.raw_text = None
        self.foreign = 0
        self.bogus_open = None

    def set_cdata_mode(self, elem, **kwargs):
        # Inside a raw-text element a browser never opens a script or style mode, but Python 3.11 would.
        if not getattr(self, "raw_text", None):
            super().set_cdata_mode(elem, **kwargs)

    def rewrite_url(self, match):
        name, equals, double, single, bare = match.groups()
        if not equals or name.lower() not in URL_NAMES:
            return match[0]
        quote = "'" if single is not None else '"'
        value = unescape(next(v for v in (double, single, bare) if v is not None))
        if not value.startswith("/") or value.startswith("//"):
            return match[0]
        parts = urlsplit(value)
        slug = parts.path.removeprefix("/blog/").rstrip("/")
        if parts.path.startswith("/blog/") and slug in ARTICLES:
            value = f"../{slug}/"
            value += "?" + parts.query if parts.query else ""
            value += "#" + parts.fragment if parts.fragment else ""
        else:
            value = self.origin + value
        return name + equals + quote + escape(value, quote=True) + quote

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            if tag == self.skipping:
                self.skip_depth += 1
            return
        if self.raw_text:
            # A browser reads everything inside these elements as text, but Python before 3.13 still
            # calls back for the markup in title, textarea, xmp, iframe, noembed and noframes.
            self.handle_data(self.get_starttag_text() or "")
            return
        if tag in ("script", "noscript"):
            # With scripting on, a browser reads noscript as raw text, so its markup must not be re-emitted.
            self.skipping = tag
            self.skip_depth = 1
            return
        attributes = dict(reversed(attrs))  # a browser keeps the first of duplicate attributes
        if (tag == "footer" and not self.in_main) or (
            tag == "button" and "Copy link to this section" in (
                attributes.get("aria-label"), attributes.get("title")
            )
        ):
            self.skipping = tag
            self.skip_depth = 1
            return
        if tag == "main":
            self.in_main = self.has_main = True
        if tag == "link":
            relations = (attributes.get("rel") or "").lower().split()
            if "preload" in relations or "modulepreload" in relations:
                return
            if "stylesheet" in relations:
                href = attributes.get("href")
                if href:
                    self.output.append(shared_css(href, self.source, self.origin, self.assets))
                return
        # Preserve raw SVG attribute casing and all article markup, minus active attributes.
        raw_tag = self.get_starttag_text()
        spans = quoted_spans(raw_tag)

        def outside_quotes(match):
            if any(s < match.start() < e for s, e in spans):
                return match[0]
            return self.rewrite_url(match)

        cleaned = clean_tag(ATTRIBUTE.sub(outside_quotes, raw_tag))
        # A browser can read the following markup as raw text (<style/>), so no attribute may hold a closing tag.
        self.output.append(cleaned[:1] + cleaned[1:].replace("<", "&lt;"))
        if tag in ("svg", "math") and not (self.get_starttag_text() or "").rstrip().endswith("/>"):
            self.foreign += 1
        if tag in ("title", "textarea", "xmp", "iframe", "noembed", "noframes") and not self.foreign:
            self.raw_text = tag
        if tag == "body":
            original = escape(f"{self.origin}/blog/{self.slug}", quote=True)
            self.output.append(
                '<div style="display:flex;flex-wrap:wrap;justify-content:space-between;'
                'gap:8px 24px;padding:12px 20px;background:#111827;color:#e5e7eb;'
                'border-bottom:1px solid #374151;font:14px/1.5 system-ui,sans-serif">'
                '<a href="https://chimericlabs.xyz/research.html" '
                'style="color:#93c5fd;text-decoration:underline">← Chimeric Labs Research</a>'
                f'<a href="{original}" style="color:#d1d5db;text-decoration:underline">'
                'First published on eth2quickstart.com</a></div>'
            )

    def handle_startendtag(self, tag, attrs):
        if tag in ("script", "noscript"):
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.skipping:
            if tag == self.skipping:
                self.skip_depth -= 1
                if not self.skip_depth:
                    self.skipping = None
            return
        if self.raw_text:
            if tag == self.raw_text:
                self.output.append(f"</{tag}>")
                self.raw_text = None
            else:
                self.handle_data(f"</{tag}>")
            return
        if tag in ("svg", "math") and self.foreign:
            self.foreign -= 1
        if tag == "main":
            self.in_main = False
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9:-]*", tag):
            self.output.append(f"</{tag}>")

    def handle_data(self, data):
        if self.skipping:
            return
        # Dropped comments and tags must not let a stray "<" join the next text into a tag.
        if self.cdata_elem == "style" and not self.raw_text:
            data = re.sub(r"<(?=[A-Za-z!/?])", "< ", data)  # svg <style> is markup to a browser
        else:
            data = data.replace("<", "&lt;")
        self.output.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")

    def handle_comment(self, data):
        if self.raw_text:
            if self.bogus_open:
                self.handle_data(f"{self.bogus_open}{data}>")
            else:
                self.handle_data(f"<!--{data}-->")
        # else: a browser closes <!--> and <!---> early, so re-emitting a comment can turn its text into markup

    def handle_decl(self, decl):
        if self.raw_text:
            self.handle_data(f"<!{decl}>")
        elif not self.skipping and re.fullmatch(r"DOCTYPE\s+html", decl.strip(), re.I):
            self.output.append(f"<!{decl}>")

    def handle_pi(self, data):
        if self.raw_text:
            self.handle_data(f"<?{data}>")

    def unknown_decl(self, data):
        if self.raw_text and data.upper().startswith("CDATA"):
            self.handle_data(f"<![{data}]]>")

    def parse_bogus_comment(self, i, report=1):
        self.bogus_open = self.rawdata[i:i + 2]
        try:
            return super().parse_bogus_comment(i, report)
        finally:
            self.bogus_open = None


def _mirror_articles(source, origin, out):
    for slug, expected in ARTICLES.items():
        page = fetch(source_url(source, f"/blog/{slug}")).decode("utf-8")
        # Next.js hydration is unnecessary because the article is server-rendered.
        page = re.sub(r"<script\b[^>]*>.*?</script\s*>", "", page, flags=re.IGNORECASE | re.DOTALL)
        title = re.search(r"<title\b[^>]*>(.*?)</title\s*>", page, re.IGNORECASE | re.DOTALL)
        if not title or not all(text.casefold() in unescape(title[1]).casefold() for text in expected):
            raise ValueError(f"{slug}: <title> must contain {expected!r}")
        # Upstream uses both header and nav wrappers for its site menu.
        page = re.sub(
            r"<(header|nav)\b[^>]*>.*?</\1\s*>",
            lambda match: "" if "Open menu" in match[0] and not re.search(
                r'''\bid\s*=\s*["']article-top["']''', match[0], re.IGNORECASE
            ) else match[0],
            page, flags=re.IGNORECASE | re.DOTALL,
        )
        parser = ArticleMirror(source, origin, slug, out / "assets")
        parser.feed(page)
        parser.close()
        if not parser.has_main:
            raise ValueError(f"{slug}: page has no <main>")
        write_asset(out / slug / "index.html", "".join(parser.output).encode("utf-8"))


def mirror(source, origin, out):
    out = Path(out)
    if os.path.realpath(out) != os.path.abspath(out):
        raise ValueError(f"refusing symlinked output path: {out}")
    stage = Path(tempfile.mkdtemp(prefix=".mirror-stage-"))
    try:
        _mirror_articles(source, origin, stage)
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                write_asset(out / path.relative_to(stage), path.read_bytes())
        for slug in ARTICLES:
            print(f"Mirrored {slug} -> {out / slug / 'index.html'}")
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="https://eth2quickstart.com")
    parser.add_argument("--origin", default="https://eth2quickstart.com")
    parser.add_argument("--out", type=Path, default=Path("_site/research/eth2"))
    args = parser.parse_args()
    try:
        mirror(args.source, args.origin.rstrip("/"), args.out)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Mirror failed: {error}\n")


if __name__ == "__main__":
    main()
