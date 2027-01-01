#!/usr/bin/env python3
"""Share tags, share bars and one page per video, from one source.

  share.py cards SITE_DIR   make the 2:1 card image each page and video needs (skips ones that exist)
  share.py apply SITE_DIR   write the og/twitter tags and share bars, and the /watch/ page for each video
  share.py check SITE_DIR   fail when a page lacks the tags, a card image that loads, or the share bar

SITE_DIR is the repo root or CI's built _site. Pages are found with check_orphans.is_page, so redirect stubs
are skipped. Titles and descriptions come only from text already on the page. X crawls the raw HTML: it
ignores #fragments and runs no JavaScript, so a video is shared through its own page under /watch/.
"""
import hashlib
import html
import os
import pathlib
import posixpath
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote, urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check_orphans import inside_root, is_page  # noqa: E402
from safe_write import _mode, refuse_symlinked_parent  # noqa: E402

SITE = "https://chimericlabs.xyz"
SKIP = {".git", ".github", ".claude", "scripts", "skills", "docs", "copy", "node_modules", "_site"}
SKIP_FILES = {  # iframe fragments (*.card.html) are skipped too
    "page.src.html", "section10-snippet.html"}
CARD_W, CARD_H = 1200, 600  # 2:1, the ratio X documents for summary_large_image
BUNDLED = 'type="__bundler/template"'
# Films whose status cards are out of date (none now); their watch pages carry STALE_NOTICE.
STALE_FILMS = set()
STALE_NOTICE = ("Update, 24 Dec 2026: the status cards in this film are out of date. The proofs were posted on 14 December "
                "and all 41 passed a computer check. Whether each statement matches the famous problem is still open. "
                "We found no peer review.")
BLOCK = re.compile(r"<!-- share:meta -->.*?<!-- /share:meta -->\n?", re.DOTALL)
BAR = re.compile(r"\n<!-- share:bar video -->.*?<!-- /share:bar -->\n|<!-- share:bar -->.*?<!-- /share:bar -->\n", re.DOTALL)
TAG_BODY = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
VIDEO = re.compile(rf"<video\b({TAG_BODY})>(.*?)</video>", re.DOTALL)
HEADING = re.compile(rf"<(h[1-4])\b({TAG_BODY})>(.*?)</\1>", re.DOTALL)
SUMMARY = re.compile(rf"<summary\b({TAG_BODY})>(.*?)</summary>", re.DOTALL)
unesc, esc = html.unescape, lambda s: html.escape(s, quote=True)


def text(s):
    return re.sub(r"\s+", " ", unesc(re.sub(r"<[^>]+>", " ", s))).strip()


ATTRS = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""")
META = re.compile(r"""<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>""", re.IGNORECASE | re.DOTALL)


def attrs(tag):
    out = {}
    for m in ATTRS.finditer(tag):  # a browser keeps the first of duplicate attributes
        out.setdefault(m.group(1).lower(), unesc(next(g for g in m.groups()[1:] if g is not None)))
    return out


def attr(tag, name):
    return attrs(tag).get(name.lower())


def meta_map(src):
    found = {}
    for tag in META.findall(src):
        a = attrs(tag)
        for key in (a.get("property"), a.get("name")):
            if key and key not in found:
                found[key] = a.get("content")
    return found


def meta(src, key):
    return meta_map(src).get(key)


TAG = re.compile(r"(<[^\s/>]+)(.*?)(/?>)$", re.S)
TAG_ATTR = re.compile(r"""([^\s"'<>/=]+)(?:(\s*=\s*)("[^"]*"|'[^']*'|[^\s"'=<>`]+))?""")
URL_ATTR_NAME = re.compile(r"(?:href|src|action|formaction|poster)$", re.I)
DANGEROUS_SCHEMES = ("javascript:", "vbscript:", "data:text/html", "data:application/xhtml+xml", "data:text/javascript")
CONTROL = re.compile(r"[\x00-\x20\x7f]")


def clean_tag(tag):
    """Drop active attributes and neutralize dangerous URLs in one start tag."""
    m = TAG.match(tag)
    if not m:
        return tag
    tag_name = m[1][1:].lower()
    if tag_name in ("base", "script"):
        return ""
    # A browser keeps the first of duplicate attributes, so any refresh value drops the tag.
    if tag_name == "meta" and any(
        name.lower() == "http-equiv" and html.unescape(val.strip("\"'")).strip().lower() == "refresh"
        for name, _, val in TAG_ATTR.findall(m[2])
    ):
        return ""
    # SVG animation can retarget an element at a javascript: or data: URL after cleaning.
    if tag_name in ("animate", "set", "animatemotion", "animatetransform"):
        for name, _, val in TAG_ATTR.findall(m[2]):
            if name.lower() != "attributename":
                continue
            target = unesc(val.strip("\"'")).strip().lower()
            if target.startswith("on") or target in ("data", "srcdoc") or URL_ATTR_NAME.search(target):
                return ""

    def fix(a):
        name, eq, val = a[1], a[2], a[3]
        low = name.lower()
        if low.startswith("on") or low == "srcdoc":
            return ""
        if val and (low == "data" or URL_ATTR_NAME.search(name)):
            url = CONTROL.sub("", html.unescape(val.strip("\"'"))).lower()
            dangerous_data = url.startswith("data:") and not (
                tag_name in ("img", "link") and url.startswith("data:image/")
            )
            if url.startswith(DANGEROUS_SCHEMES) or dangerous_data:
                return f'{name}{eq}"#"'
        return a[0]

    return m[1] + TAG_ATTR.sub(fix, m[2]) + m[3]


def _atomic_write(dst, suffix, save):
    refuse_symlinked_parent(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    refuse_symlinked_parent(dst)
    fd, tmp = tempfile.mkstemp(prefix=".share-", suffix=suffix, dir=os.fspath(dst.parent))
    os.close(fd)
    tmp = pathlib.Path(tmp)
    try:
        save(tmp)
        os.chmod(tmp, _mode(dst))
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def write_inside(root, path, text):
    if not inside_root(root, path):
        return False
    _atomic_write(path, ".tmp", lambda tmp: tmp.write_text(text, encoding="utf-8"))
    return True


def atomic_save(dst, save):
    _atomic_write(dst, dst.suffix, save)


def pages(root):
    for p in sorted(root.rglob("*.html")):
        rel = p.relative_to(root)
        if SKIP & set(rel.parts[:-1]) or rel.name in SKIP_FILES or rel.name.endswith(".card.html") or rel.parts[:2] == ("games", "play"):
            continue
        if not inside_root(root, p) or not is_page(p):
            continue
        yield p


def url_of(root, p):
    rel = p.relative_to(root).as_posix()
    rel = rel.removesuffix("index.html")
    return f"{SITE}/{rel}"


def page_slug(rel):
    slug = re.sub(r"(^|/)index\.html$|\.html$", "", rel).replace("/", "-")
    return slug if slug not in (".", "..") else "page"


def card_rel(root, p):
    """Where a page's card lives, relative to the site root; a watch page keeps its own beside it."""
    rel = p.relative_to(root).as_posix()
    if rel.startswith("watch/"):
        return pathlib.PurePosixPath(rel).parent.as_posix() + "/card.jpg"
    slug = page_slug(rel) or "home"
    return f"assets/cards/{slug}.jpg"


def local_asset(root, p, url):
    """Path on disk for an og:image URL or relative reference, or None when it is off-site."""
    if not url:
        return None
    path = url.split("?", 1)[0].split("#", 1)[0]
    if path.startswith(SITE + "/"):
        target = root / path[len(SITE) + 1:]
    elif "://" in path or path.startswith("//"):
        return None
    elif path.startswith("/"):
        target = root / path.lstrip("/")
    else:
        target = p.parent / path
    return target if inside_root(root, target) else None


def shorten(s, n):
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0].rstrip(",;:. ") + "…"


def read_page(root, p):
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        sys.exit(f"{p.relative_to(root)}: not valid UTF-8 ({error}); convert it before sharing it")


def page_info(root, p, src=None, metas=None):
    raw = read_page(root, p) if src is None else src
    src = BAR.sub("", raw)  # offsets of videos must not count bars written by an earlier run
    if metas is None:
        metas = meta_map(raw)
    title = metas.get("og:title")
    if not title:
        title_tag = re.search(r"<title>(.*?)</title>", src, re.DOTALL)
        if not title_tag:
            sys.exit(f"{p.relative_to(root)}: no og:title or <title> to use as its title")
        title = text(title_tag.group(1))
    desc = metas.get("og:description") or metas.get("description")
    if not desc:  # a page with no description: its first paragraph, already on the page
        body = re.search(r"<(?:article|main)\b.*", src, re.DOTALL)
        para = re.search(r"<p\b[^>]*>(.*?)</p>", body.group(0) if body else src, re.DOTALL)
        desc = text(para.group(1)) if para else ""
    desc = desc or title
    return {"src": src, "title": title, "desc": desc, "og_image": metas.get("og:image"),
            "type": metas.get("og:type") or ("website" if p.parent == root else "article")}


CAP = re.compile(r'<p\b[^>]*class="(?:meta|figcap)[^"]*"[^>]*>(.*?)</p>', re.DOTALL)
EDGE = re.compile(r'<h[1-4]\b|<summary\b|<video\b|class="vcell"|</?details\b|</?figure\b')


def caption(src, prev_end, start, end):
    """The caption after the video, up to the next heading or video; else the one before it, in the same cell."""
    nxt = EDGE.search(src, end)
    m = CAP.search(src, end, nxt.start() if nxt else len(src))
    if m:
        return text(m.group(1))
    edges = list(EDGE.finditer(src, prev_end, start))
    m = CAP.search(src, edges[-1].start() if edges else prev_end, start)
    return text(m.group(1)) if m else None


def videos(src):
    """Each shareable video in a page: its mp4, poster, title and caption, all from the page's own text."""
    marks = [(m.start(), "h", text(m.group(3)), attr(m.group(2), "id")) for m in HEADING.finditer(src)]
    for m in SUMMARY.finditer(src):
        marks.append((m.start(), "s", text(m.group(2)), attr(src[src.rfind("<details", 0, m.start()):m.start()], "id")))
    marks.sort()
    out, prev_end = [], 0
    for m in VIDEO.finditer(src):
        tag, inner = m.group(1), m.group(2)
        if "autoplay" in tag:  # decorative outro loop, not a film
            prev_end = m.end()
            continue
        mp4 = None
        for sm in re.finditer(rf"<source\b({TAG_BODY})>", inner, re.DOTALL):
            candidate = attr(sm.group(1), "src")
            if candidate and candidate.endswith(".mp4"):
                mp4 = candidate
                break
        poster = attr(tag, "poster")
        if not (mp4 and poster):
            sys.exit(f"video without an mp4 and a poster near char {m.start()}")
        title, anchor = attr(tag, "aria-label"), None
        for pos, kind, t, hid in reversed(marks):  # nearest heading, or summary of the details it sits in, before it
            if pos < m.start() and (kind == "h" or src.rfind("<details", 0, m.start()) > src.rfind("</details>", 0, m.start())):
                title, anchor = title or t, hid
                break
        cap = caption(src, prev_end, m.start(), m.end())
        out.append({"mp4": mp4, "poster": poster, "title": title, "caption": cap,
                    "w": attr(tag, "width") or "1280", "h": attr(tag, "height") or "720",
                    "watch_href": attr(tag, "data-watch-href"), "watch_label": attr(tag, "data-watch-label"),
                    "watch_at": attr(tag, "data-watch-at"), "watch_at_label": attr(tag, "data-watch-at-label"),
                    "get": attr(tag, "data-watch-get"), "get_label": attr(tag, "data-watch-get-label"),
                    "get_note": attr(tag, "data-watch-get-note"),
                    "lang": attr(tag, "lang"), "anchor": anchor, "end": m.end(),
                    "tracks": re.findall(r"<track\b[^>]*>", inner)})
        prev_end = m.end()
        if not title:
            sys.exit(f"video {mp4} has no aria-label, heading or summary to title it")
    titles = [v["title"] for v in out]
    for v in out:  # two videos with one title: tell them apart by their caption
        if titles.count(v["title"]) > 1 and v["caption"]:
            v["title"] = f'{v["title"]}: {v["caption"]}'
    return out


def stem(v):
    name = pathlib.PurePosixPath(v["mp4"]).stem
    return name if name not in ("", ".", "..") else "video"


def rel_prefix(root, p):
    return "../" * (len(p.relative_to(root).parts) - 1)


def tweet_url(url, title):
    if url == SITE + "/demos/breach/":
        url += "?src=x"
    return f"https://x.com/intent/post?text={quote(title)}&url={quote(url, safe='')}"


def bar(url, title, label, video_page=None):
    mark = f"<!-- share:bar{' video' if video_page else ''} -->"
    link = f'<a href="{esc(video_page)}">Video page</a>\n' if video_page else ""
    return (f'{mark}<div class="share" role="group" aria-label="{esc(label)}">\n<span class="share-h">Share</span>\n{link}'
            f'<a href="{esc(tweet_url(url, title))}" target="_blank" rel="noopener noreferrer">Share on X</a>\n'
            f'<button type="button" data-copy="{esc(url)}" hidden>Copy link</button>\n</div>\n<!-- /share:bar -->\n')


def image_url(root, p):
    f = root / card_rel(root, p)
    if not inside_root(root, f):
        sys.exit(f"card image {card_rel(root, p)} is outside the site")
    if not f.exists():
        sys.exit(f"no card image {f.relative_to(root)}: run `share.py cards` first")
    return f"{SITE}/{card_rel(root, p)}?v={hashlib.sha1(f.read_bytes()).hexdigest()[:8]}"


def _share_meta_tag(tag):
    a = attrs(tag)
    return (a.get("property") or "").strip().lower().startswith("og:") or \
        (a.get("name") or "").strip().lower().startswith("twitter:")


def tags(root, p, info, extra="", collapsible=False):
    t, d, u, img = info["title"], info["desc"], url_of(root, p), image_url(root, p)
    try:
        dims = size(root / card_rel(root, p)) or (CARD_W, CARD_H)
    except OSError:
        dims = (CARD_W, CARD_H)
    pairs = [("property", "og:site_name", "ChimericLabs"), ("property", "og:title", t), ("property", "og:description", d),
             ("property", "og:type", info["type"]), ("property", "og:url", u), ("property", "og:image", img),
             ("property", "og:image:width", str(dims[0])), ("property", "og:image:height", str(dims[1])),
             ("property", "og:image:alt", t), ("name", "twitter:card", "summary_large_image"),
             ("name", "twitter:title", shorten(t, 70)), ("name", "twitter:description", shorten(d, 200)),
             ("name", "twitter:image", img), ("name", "twitter:image:alt", t)]
    body = "".join(f'<meta {k}="{n}" content="{esc(v)}">\n' for k, n, v in pairs) + extra
    pre = rel_prefix(root, p)
    disclose = f'<link rel="stylesheet" href="{pre}assets/disclose.css">\n' if collapsible else ""
    return (f'<!-- share:meta -->\n{body}<link rel="stylesheet" href="{pre}assets/share.css">\n{disclose}'
            f'<script type="module" src="{pre}assets/share.js"></script>\n<!-- /share:meta -->\n')


def put_block(src, block):
    src = META.sub(lambda m: "" if _share_meta_tag(m.group(0)) else m.group(0), src)
    old = BLOCK.search(src)
    src = BLOCK.sub("", src)
    if "</head>" not in src:
        sys.exit("no </head> to put the share tags before")
    head = src.find("</head>")
    if old and old.start() < head:  # keep whatever follows the old block (seo-ld, page styles) behind the new one
        return src[: old.start()] + block + src[old.start():]
    return src.replace("</head>", block + "</head>", 1)


def put_bars(src, page_bar, vbars):
    src = BAR.sub("", src)
    if BUNDLED in src:  # the page lives inside a JSON string; a bar there would break it
        return src
    for end, b in sorted(vbars, reverse=True):
        src = src[:end] + "\n" + b + src[end:]
    for anchor in ("</main>", "<footer", "</body>"):
        if anchor in src:
            return src.replace(anchor, page_bar + anchor, 1)
    sys.exit("no </main>, <footer or </body> to put the share bar before")


def watch_dir(root, p, v):
    return root / "watch" / page_slug(p.relative_to(root).as_posix()) / stem(v)


def dim(value, default):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return n if n > 0 else default


def safe_tracks(tracks, pre, at):
    out = []
    for tag in tracks:
        a = attrs(tag)
        bits = []
        for key in ("kind", "srclang", "label"):
            if a.get(key):
                bits.append(f'{key}="{esc(a[key])}"')
        if a.get("src"):
            probe = a["src"].replace("\\", "/")  # a browser reads a backslash as a slash in an http(s) URL
            rel = at(probe)
            if rel == ".." or rel.startswith("../"):
                sys.exit(f"track src {a['src']} leaves the site")
            bits.append(f'src="{esc(pre + rel)}"')
        out.append("<track " + " ".join(bits) + ">\n")
    return "".join(out)


FONT_HOSTS = {"fonts.googleapis.com", "fonts.gstatic.com"}
C0_SPACE = re.compile(r"^[\x00-\x20]+|[\x00-\x20]+$")
ATTR_TOKEN = re.compile(r"""([^\s/>=]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]*))?""")


def safe_href(href):
    """Whether a head link href stays on this site, a data image or Google Fonts, read the way a browser reads it."""
    h = C0_SPACE.sub("", href)
    h = re.sub(r"[\t\n\r]", "", h)
    probe = h.replace("\\", "/")  # a browser reads a backslash as a slash in an http(s) URL
    if probe.startswith("//"):  # any run of leading slashes points at another origin
        try:
            host = urlsplit("https://" + probe.lstrip("/")).hostname
        except ValueError:
            return False
        return (host or "").lower() in FONT_HOSTS
    try:
        u = urlsplit(probe)
    except ValueError:
        return False
    if not u.scheme and not u.netloc:
        return True  # relative or root-relative: the site's own file
    if u.scheme == "data":
        return probe.lower().startswith("data:image/")
    return u.scheme in ("", "https") and (u.hostname or "").lower() in FONT_HOSTS


def head_link(tag):
    """A head link safe to carry to a watch page: a local or data icon, or a Google Fonts request. Never another origin."""
    t = clean_tag(tag)
    if not t:
        return ""
    m = TAG.match(t)
    if not m:
        return ""
    for a in ATTR_TOKEN.finditer(m[2]):  # every value, as a browser reads them (unquoted values keep '=')
        name, raw = a[1].lower(), a[2]
        if name == "imagesrcset":  # a second URL a preload could fetch
            return ""
        if name == "href":
            href = "" if raw is None else unesc(raw[1:-1] if raw[:1] in "\"'" else raw)
            if not safe_href(href):
                return ""
    return t


def watch_page(root, p, info, v):
    w, h = dim(v["w"], 1280), dim(v["h"], 720)
    sizing = ' .film { max-width: 26rem; margin-inline: auto; }' if h > w else ''  # portrait video: keep it on screen
    if h == w:
        sizing = ' .film { max-width: min(36rem, 68vh); margin-inline: auto; }'
    d = watch_dir(root, p, v)
    t = v["title"] if v["title"].lower() in info["title"].lower() or info["title"].lower() in v["title"].lower() \
        else f'{v["title"]} — {info["title"]}'
    vi = {"title": t, "desc": v["caption"] or info["desc"], "type": "video.other"}
    base = p.parent.relative_to(root).as_posix()
    at = lambda f: posixpath.normpath(f.lstrip("/") if f.startswith("/") else f"{base}/{f}")  # a video reused from another page keeps a clean URL

    def site_rel(f, what):
        probe = f.replace("\\", "/")  # a browser reads a backslash as a slash in an http(s) URL
        rest = probe[len(SITE) + 1:] if probe.startswith(SITE + "/") else None
        if rest:
            probe = "/" + rest  # site-root absolute, not relative to this page
        elif "://" in probe or probe.startswith("//"):
            sys.exit(f"{p.relative_to(root)}: video {what} {f} is not on this site")
        rel = at(probe)
        if rel == ".." or rel.startswith("../"):
            sys.exit(f"{p.relative_to(root)}: video {what} {f} leaves the site")
        return rel

    mp4_rel, poster_rel = site_rel(v["mp4"], "mp4"), site_rel(v["poster"], "poster")
    mp4 = esc(f"{SITE}/{mp4_rel}")
    pre = "../" * len(d.relative_to(root).parts)
    rel_mp4, rel_poster = esc(f"{pre}{mp4_rel}"), esc(f"{pre}{poster_rel}")
    vtags = (f'<meta property="og:video" content="{mp4}">\n<meta property="og:video:secure_url" content="{mp4}">\n'
             f'<meta property="og:video:type" content="video/mp4">\n<meta property="og:video:width" content="{w}">\n'
             f'<meta property="og:video:height" content="{h}">\n')
    head_match = re.search(r"<head>(.*?)</head>", info["src"], re.DOTALL)
    if not head_match:
        sys.exit(f"{p.relative_to(root)}: no <head> to build the watch page for {stem(v)}")
    head = head_match.group(1)
    icon = re.search(r'<link rel="icon"(?:[^>"\']|"[^"]*"|\'[^\']*\')*>', head)
    icon_text = head_link(icon.group(0)) if icon else ""
    fonts = "".join(head_link(tag) + "\n" for tag in re.findall(r'<link (?:rel="preconnect"|href="https://fonts)[^>]*>', head))
    links = "".join(f'<a href="{pre}{h}" class="site-nav-link">{n}</a>\n' for h, n in
                    (("portfolio.html", "Portfolio"), ("research.html", "Research"), ("index.html#services", "Services")))
    nav = (f'<header class="site-header">\n<div class="site-header-inner">\n<a href="{pre}index.html" class="site-brand inline-flex">ChimericLabs</a>\n'
           f'<nav class="site-nav" aria-label="Primary">\n{links}</nav>\n</div>\n</header>')
    stale = stem(v) in STALE_FILMS and d.parent.name in ("research-abc", "research-filmkit")
    notice = f'<p class="small" role="note">{esc(STALE_NOTICE)}</p>\n' if stale else ""
    if stale:
        sizing += ' .art [role="note"] + .film { margin-top: var(--space-4, 1.5rem); }'
    vlang = esc(v["lang"]) if v["lang"] else ""
    lang = f' lang="{vlang}"' if vlang else ""
    tracks = safe_tracks(v["tracks"], pre, at)
    # Only include an extra link for a playable demo on this site.
    more = ""
    inline = " playsinline" if h == w else ""
    href, label = v.get("watch_href"), v.get("watch_label")
    if label and re.fullmatch(re.escape(SITE) + r"/demos/[a-z0-9-]+/(?:\?src=filmkit)?", href or ""):
        more = (f'<p class="figcap">{esc(vi["desc"])}</p>\n'
                f'<p><a href="{esc(href)}">{esc(label)}</a>.</p>\n')
    elif label and re.fullmatch(re.escape(SITE) + r"/assets/[a-z0-9/-]+\.mp4", href or ""):  # a longer cut of the same film
        more = f'<p><a href="{esc(href)}">{esc(label)}</a></p>\n'
        if v.get("watch_at") and v.get("watch_at_label"):
            more += f'<p><a href="{esc(href)}#t={int(v["watch_at"])}">{esc(v["watch_at_label"])}</a></p>\n'
    get, get_label = v.get("get"), v.get("get_label")
    if get_label and re.fullmatch(r"https://github\.com/chimera-defi/chimericlabs-llc/releases/download/[a-z0-9-]+/[A-Za-z0-9._-]+", get or ""):
        more += f'<p><a href="{esc(get)}">{esc(get_label)}</a></p>\n'
        if v.get("get_note"):
            more += f'<p>{esc(v["get_note"])}</p>\n'
    back = f'{pre}{base + "/" if base != "." else ""}{"" if p.name == "index.html" else p.name}'
    back_href = esc(back + ("#" + v["anchor"] if v["anchor"] else ""))
    doc = (f'<!doctype html>\n<html lang="{vlang or "en"}">\n<head>\n<meta charset="utf-8">\n'
           f'<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>{esc(t)}</title>\n'
           f'<meta name="description" content="{esc(vi["desc"])}">\n<link rel="canonical" href="{esc(url_of(root, d / "index.html"))}">\n'
           f'{icon_text}\n{fonts}<link rel="stylesheet" href="{pre}assets/field-lab/tokens.css">\n'
           f'<link rel="stylesheet" href="{pre}assets/field-lab/field-lab.css">\n<link rel="stylesheet" href="{pre}assets/site.css">\n'
           f'<link rel="stylesheet" href="{pre}assets/article.css">\n<style>.art h1 + .film {{ margin-top: var(--space-4, 1.5rem); }} .film {{ display: block; width: 100%; height: auto; border: 1px solid var(--line); }}{sizing}</style>\n</head>\n<body>\n<a class="skip" href="#article">Skip to content</a>\n'
           f'{nav}\n<main class="art-wrap">\n<nav class="art-crumb" aria-label="Breadcrumb"><a href="{back_href}">'
           f'&larr; {esc(info["title"])}</a></nav>\n<article class="art" id="article">\n<h1{lang}>{esc(v["title"])}</h1>\n{notice}'
           f'<video class="film" controls preload="none"{inline} poster="{rel_poster}" width="{w}" height="{h}"{lang}>\n'
           f'<source src="{rel_mp4}" type="video/mp4">\n{tracks}</video>\n{more}</article>\n</main>\n</body>\n</html>\n')
    return d, doc, vi, vtags


def apply(root):
    made, seen = [], set()
    for p in list(pages(root)):
        if "watch" in p.relative_to(root).parts[:1]:
            continue
        info = page_info(root, p)
        if BUNDLED in info["src"]:
            continue
        for v in videos(info["src"]):
            d, doc, vi, vtags = watch_page(root, p, info, v)
            if d in seen:
                sys.exit(f"two videos named {stem(v)} on {p}: one page would overwrite the other")
            target = d / "index.html"
            if not inside_root(root, target):
                continue
            seen.add(d)
            made.append((target, vi, vtags, doc))
    outputs = []
    for f, vi, vtags, doc in made:
        src = put_block(doc, tags(root, f, vi, vtags))
        src = put_bars(src, bar(url_of(root, f), vi["title"], "Share this video"), [])
        outputs.append((f, src))
    for p in pages(root):
        if "watch" in p.relative_to(root).parts[:1]:
            continue
        info = page_info(root, p)
        vs = [] if BUNDLED in info["src"] else videos(info["src"])
        vbars = [(v["end"], bar(url_of(root, watch_dir(root, p, v) / "index.html"), v["title"], f'Share {v["title"]}',
                                rel_prefix(root, p) + watch_dir(root, p, v).relative_to(root).as_posix() + "/"))
                 for v in vs]
        src = put_bars(info["src"], bar(url_of(root, p), info["title"], "Share this page"), vbars)
        outputs.append((p, put_block(src, tags(root, p, info, collapsible="<details" in src))))
    for target, text in outputs:
        write_inside(root, target, text)
    print(f"{len(made)} video pages, {sum(1 for _ in pages(root))} pages")


def check(root):
    bad, count, expected, watch_pages, card_owners = [], 0, {}, set(), {}
    for p in pages(root):
        count += 1
        rel, src = p.relative_to(root), read_page(root, p)
        metas = meta_map(src)
        info = page_info(root, p, src, metas)
        want = {"og:title": info["title"], "og:url": url_of(root, p), "twitter:card": "summary_large_image"}
        for k, v in want.items():
            got = metas.get(k)
            if (got or "").strip() != v:
                bad.append(f"{rel}: {k} is {got!r}, want {v!r}")
        for k in ("og:description", "twitter:title", "twitter:description", "twitter:image", "og:image", "twitter:image:alt"):
            if not metas.get(k):
                bad.append(f"{rel}: missing {k}")
        img = (metas.get("twitter:image") or "").split("?")[0]
        card_path = card_rel(root, p)
        if card_path in card_owners:
            bad.append(f"{rel}: card image {card_path} is also used by {card_owners[card_path]}")
        else:
            card_owners[card_path] = rel.as_posix()
        card = root / card_path
        if img != f"{SITE}/{card_path}":
            bad.append(f"{rel}: twitter:image {img} is not this page's card {card_path}")
        elif not inside_root(root, card):
            bad.append(f"{rel}: card image {card_path} points outside the site")
        elif not card.exists():
            bad.append(f"{rel}: card image {card_path} is missing")
        else:
            try:
                dims = size(card)
            except OSError:
                bad.append(f"{rel}: card image {card_path} is not a readable image")
            else:
                if dims and not (dims[0] >= 300 and abs(dims[0] / dims[1] - 2) < 0.02):
                    bad.append(f"{rel}: card is {dims}, want 2:1 and at least 300 wide")
        if metas.get("twitter:title") != shorten(metas.get("og:title") or "", 70) or metas.get("twitter:image") != metas.get("og:image"):
            bad.append(f"{rel}: twitter:title or twitter:image does not match the og tags")
        if BUNDLED not in src and "<!-- share:bar -->" not in src:
            bad.append(f"{rel}: no share bar")
        is_watch = "watch" in rel.parts[:1]
        if is_watch:
            watch_pages.add(rel.as_posix())
        vs = [] if is_watch or BUNDLED in src else videos(src)
        if not is_watch and BUNDLED not in src and src.count("<!-- share:bar video -->") != len(vs):
            bad.append(f"{rel}: a video has no share bar")
        for v in vs:
            w = watch_dir(root, p, v) / "index.html"
            w_rel = w.relative_to(root).as_posix()
            if w_rel in expected:
                bad.append(f"{rel}: video {v['mp4']} shares page {w_rel} with {expected[w_rel]}")
            else:
                expected[w_rel] = rel.as_posix()
            if not w.exists():
                bad.append(f"{rel}: video {v['mp4']} has no page {w_rel}")
    for w_rel in sorted(watch_pages - set(expected)):
        bad.append(f"{w_rel}: video page has no source video")
    if count == 0:
        print(f"share.py: no pages found in {root}", file=sys.stderr)
        return 1
    print("\n".join(bad) or f"share tags ok on {count} pages")
    return 1 if bad else 0


def size(f):
    try:
        from PIL import Image
        with Image.open(f) as im:
            return im.size
    except ImportError:
        return None


def crop2(src, dst, play=False):
    """The whole frame, scaled to the card's height on the site's dark ground, so no caption is cut."""
    from PIL import Image, ImageDraw
    im = Image.open(src).convert("RGB")
    h = min(CARD_H, im.height)
    im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS)
    card = Image.new("RGB", (h * 2, h), "#0A1311")
    card.paste(im, ((card.width - im.width) // 2, 0))
    if play:
        r, (cx, cy) = h // 8, (card.width // 2, h // 2)
        ov = Image.new("RGBA", card.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(0, 0, 0, 150))
        d.polygon([(cx - r // 3, cy - r // 2), (cx - r // 3, cy + r // 2), (cx + r // 2, cy)], fill=(255, 255, 255, 235))
        card = Image.alpha_composite(card.convert("RGBA"), ov).convert("RGB")
    atomic_save(dst, lambda out: card.save(out, quality=88, optimize=True))


def text_card(title, dst):
    """The page's own title on the site's dark ground, drawn by headless Chrome (the host has only DejaVu)."""
    page = (f'<body style="margin:0;width:{CARD_W}px;height:{CARD_H}px;background:#0A1311;color:#E6EFEA;display:flex;'
            f'align-items:center;border-left:24px solid #FF6A3A;box-sizing:border-box;padding:0 72px;'
            f'font:800 {72 if len(title) < 50 else 56 if len(title) < 90 else 44}px/1.12 \'Archivo\',\'DejaVu Sans\',sans-serif">'
            f'<div>{esc(title)}</div></body>')
    with tempfile.TemporaryDirectory() as tmp:
        f, png = pathlib.Path(tmp) / "c.html", pathlib.Path(tmp) / "c.png"
        f.write_text(f'<meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Archivo:wght@800&display=block" rel="stylesheet">{page}')
        subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--hide-scrollbars", "--virtual-time-budget=4000",
                        f"--window-size={CARD_W},{CARD_H}", f"--screenshot={png}", f.as_uri()],
                       check=True, capture_output=True, timeout=60)
        from PIL import Image
        atomic_save(dst, lambda out: Image.open(png).convert("RGB").save(out, quality=88, optimize=True))


def cards(root):
    n = 0
    for p in pages(root):
        if "watch" in p.relative_to(root).parts[:1]:
            continue
        info = page_info(root, p)
        vs = [] if BUNDLED in info["src"] else videos(info["src"])
        poster_paths = {path.resolve() for v in vs if (path := local_asset(root, p, v["poster"]))}
        for v in vs:
            d = watch_dir(root, p, v)
            target = d / "card.jpg"
            if inside_root(root, target) and not target.exists():
                poster = local_asset(root, p, v["poster"])
                if not poster or not poster.is_file():
                    sys.exit(f"{p.relative_to(root)}: no poster image {v['poster']} for {stem(v)}")
                crop2(poster, target, play=True)
                n += 1
        dst = root / card_rel(root, p)
        if inside_root(root, dst) and not dst.exists():
            own = local_asset(root, p, info["og_image"])
            if own and own.exists() and own.resolve() in poster_paths:  # a video's poster, else the title
                crop2(own, dst)
            else:
                try:
                    text_card(re.sub(r"\s+", " ", info["title"]), dst)
                except (OSError, subprocess.SubprocessError) as error:
                    sys.exit(f"{p.relative_to(root)}: could not draw title card {dst.relative_to(root)}: {error}")
            n += 1
    print(f"{n} cards written")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("cards", "apply", "check"):
        sys.exit(__doc__)
    r = pathlib.Path(sys.argv[2]).resolve()
    if not r.is_dir():
        sys.exit(f"share.py: site dir {r} does not exist or is not a directory")
    try:
        sys.exit({"cards": cards, "apply": apply, "check": check}[sys.argv[1]](r) or 0)
    except (OSError, UnicodeError) as error:
        sys.exit(f"share.py: {error}")
