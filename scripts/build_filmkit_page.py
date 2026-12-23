#!/usr/bin/env python3
"""Build the film list on research/filmkit/index.html from research/filmkit/films.json.

The page keeps its own head, lede and share tags; this fills the regions between
<!-- gen:NAME --> and <!-- /gen:NAME --> (toc, count, films) and the meta description.
Adding a film is one entry in films.json, then:
  python3 scripts/build_filmkit_page.py && python3 scripts/share.py cards . && python3 scripts/share.py apply . && python3 scripts/seo.py apply
--check exits 1 when the page differs from the data (share bars, which share.py writes, are ignored).
Python 3 standard library only.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import share
from build_building_page import fill
from safe_write import check_input

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "research" / "filmkit"
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def seconds(s):
    return f"{s:.1f}".rstrip("0").rstrip(".") + " s"


txt = lambda s: html.escape(str(s), quote=False)
attr = lambda s: html.escape(str(s), quote=True)


def safe_href(value):
    """A link target: http(s) or relative, never javascript:, data: or protocol-relative."""
    if not isinstance(value, str):
        return ""
    if "\\" in value or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value):
        return ""
    compact = "".join(ch for ch in value if ch > " " and ch != "\x7f")
    # Browsers treat backslashes as slashes for http(s) URLs, so any two leading
    # slash-like characters (//, \\, /\, \/ etc.) are protocol-relative.
    if len(compact) >= 2 and compact[0] in "/\\" and compact[1] in "/\\":
        return ""
    try:
        parts = urlsplit(value)
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("", "http", "https"):
        return ""
    return value


def card(f):
    tall = " tall" if f["h"] > f["w"] else ""
    kicker = f'{txt(f["kicker"])}. ' if f.get("kicker") else ""
    more = ""
    if f.get("link"):
        href = safe_href(f["link"][0])
        more = f' <a href="{attr(href)}">{txt(f["link"][1])}</a>.' if href else ""
    note = f'<p>{f.get("note", "")}{more}</p>\n'.replace("<p> ", "<p>") if f.get("note") or more else ""
    return (f'<section class="film-card">\n<h2 id="{attr(f["id"])}">{txt(f["title"])}</h2>\n'
            f'<p class="small">{kicker}{seconds(f["seconds"])}, {txt(f["aspect"])}.</p>\n'
            f'<video class="film{tall}" width="{attr(f["w"])}" height="{attr(f["h"])}" controls preload="none" playsinline '
            f'poster="{attr(f["poster"])}"><source src="{attr(f["mp4"])}" type="video/mp4"></video>\n'
            f'<p class="figcap">{f["line"]}</p>\n{note}</section>\n')


def build(text, data):
    films = data["films"]
    toc = "".join(f'<li><a href="#{attr(f["id"])}">{txt(f["title"])}</a></li>' for f in films) + '<li><a href="#credits">Credits</a></li>'
    credits = "".join(f'<p class="small">{txt(f["title"])}: {f["credits"]}</p>\n' for f in films)
    body = ("\n" + "".join(card(f) for f in films) + '<footer>\n<h2 id="credits">Credits</h2>\n' + credits
            + '<p class="small">Not affiliated with or endorsed by any person or company named or shown.</p>\n'
            + '<p class="small">On behalf of ChimericLabs.</p>\n</footer>\n')
    text = fill(text, "toc", toc)
    text = fill(text, "count", WORDS[len(films)].capitalize() if len(films) < len(WORDS) else str(len(films)))
    text = fill(text, "films", body)
    return re.sub(r'(<meta name="description" content=")[^"]*(">)',
                  lambda m: m.group(1) + attr(data["description"]) + m.group(2), text, count=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if the page differs from films.json")
    args = ap.parse_args()
    page = DIR / "index.html"
    try:
        data = json.loads(check_input(DIR / "films.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        sys.exit(f"films.json: {error}")
    if not isinstance(data, dict) or not isinstance(data.get("description"), str) or not isinstance(data.get("films"), list):
        sys.exit("films.json: expected a description string and a films list")
    required = ("id", "title", "seconds", "aspect", "w", "h", "poster", "mp4", "line", "credits")
    for f in data["films"]:
        if not isinstance(f, dict):
            sys.exit("films.json: each film must be an object")
        missing = [key for key in required if key not in f]
        if missing:
            sys.exit(f'films.json: film {f.get("id", "?")} is missing {", ".join(missing)}')
        fid = f.get("id", "?")
        for key in ("id", "title", "aspect", "poster", "mp4", "line", "credits"):
            if not isinstance(f[key], str) or not f[key].strip():
                sys.exit(f"films.json: film {fid} field {key} must be a non-empty string")
        for key in ("seconds", "w", "h"):
            if isinstance(f[key], bool) or not isinstance(f[key], (int, float)) or f[key] <= 0:
                sys.exit(f"films.json: film {fid} field {key} must be a positive number")
        for key in ("kicker", "note"):
            if key in f and not isinstance(f[key], str):
                sys.exit(f"films.json: film {fid} field {key} must be a string")
        if "link" in f and not (isinstance(f["link"], (list, tuple)) and len(f["link"]) == 2
                                and all(isinstance(part, str) for part in f["link"])):
            sys.exit(f"films.json: film {fid} field link must be [href, label]")
        for key in ("mp4", "poster"):
            target = (DIR / f[key]).resolve()
            if not target.is_relative_to(Path(ROOT).resolve()):
                sys.exit(f'{fid}: {key} {f[key]} is outside the repo')
            if not target.is_file():
                sys.exit(f'{fid}: {key} {f[key]} is missing')
    root = ROOT if DIR.absolute().is_relative_to(Path(ROOT).absolute()) else DIR
    if not share.inside_root(root, page):
        sys.exit("research/filmkit/index.html: refusing to read or write outside the repo")
    try:
        old = check_input(page).read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        sys.exit(f"research/filmkit/index.html: {error}")
    new = build(old, data)
    if args.check:
        if share.BAR.sub("", old) != share.BAR.sub("", new):
            sys.exit("research/filmkit/index.html does not match films.json: run scripts/build_filmkit_page.py")
        print(f"ok: filmkit page matches films.json ({len(data['films'])} films)")
        return
    if not share.write_inside(root, page, new):
        sys.exit("research/filmkit/index.html: refusing to write outside the repo")
    print(f"ok: {len(data['films'])} films; now run share.py cards, share.py apply and seo.py apply")


if __name__ == "__main__":
    main()
