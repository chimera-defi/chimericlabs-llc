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
import math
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
    shape = " tall" if f["h"] > f["w"] else " square" if f["h"] == f["w"] else ""
    kicker = f'{txt(f["kicker"])}. ' if f.get("kicker") else ""
    more = watch = ""
    if f.get("link"):
        href = safe_href(f["link"][0])
        more = f' <a href="{attr(href)}">{txt(f["link"][1])}</a>.' if href else ""
        if href and f.get("watch_link") is True:
            watch = f' data-watch-href="{attr(href)}" data-watch-label="{attr(f["link"][1])}"'
    note = f'<p>{f.get("note", "")}{more}</p>\n'.replace("<p> ", "<p>") if f.get("note") or more else ""
    return (f'<section class="film-card">\n<h2 id="{attr(f["id"])}">{txt(f["title"])}</h2>\n'
            f'<p class="small">{kicker}{seconds(f["seconds"])}, {txt(f["aspect"])}.</p>\n'
            f'<video class="film{shape}" width="{attr(f["w"])}" height="{attr(f["h"])}" controls preload="none" playsinline{watch} '
            f'poster="{attr(f["poster"])}"><source src="{attr(f["mp4"])}" type="video/mp4"></video>\n'
            f'<p class="figcap">{f["line"]}</p>\n{note}</section>\n')


def grouped_body(films, groups):
    if not isinstance(groups, list):
        sys.exit("films.json: groups must be a list")
    by_id = {f["id"]: f for f in films}
    seen, toc, parts, gids = [], [], [], set()
    for g in groups:
        if not isinstance(g, dict):
            sys.exit("films.json: each group must be an object")
        gid, gtitle = g.get("id"), g.get("title")
        if not isinstance(gid, str) or not gid.strip() or not isinstance(gtitle, str) or not gtitle.strip():
            sys.exit("films.json: each group needs a non-empty id and title")
        if gid in gids or gid == "credits" or gid in by_id:
            sys.exit(f"films.json: group id {gid} collides with another anchor")
        gids.add(gid)
        for key in ("notice", "blurb", "style"):
            if key in g and not isinstance(g[key], str):
                sys.exit(f"films.json: group {gid} field {key} must be a string")
        labels = g.get("labels", {})
        if not isinstance(labels, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                               for k, v in labels.items()):
            sys.exit(f"films.json: group {gid} labels must map film ids to strings")
        raw_films = g.get("films")
        if not isinstance(raw_films, list) or any(not isinstance(fid, str) for fid in raw_films):
            sys.exit(f"films.json: group {gid} films must be a list of film ids")
        gfilms = [by_id.get(fid) for fid in raw_films]
        if any(f is None for f in gfilms):
            sys.exit(f"films.json: group {gid} names an unknown film")
        seen.extend(f["id"] for f in gfilms)
        items = "".join(f'<li><a href="#{attr(f["id"])}">{txt(labels.get(f["id"]) or f.get("toc") or f["title"])}</a></li>'
                        for f in gfilms)
        toc.append(f'<li class="toc-group"><a href="#{attr(gid)}">{txt(gtitle)}</a><ol>{items}</ol></li>')
        intro = ""
        if g.get("notice"):
            intro += f'<p class="film-group-note"><strong>{txt(g["notice"])}</strong></p>\n'
        if g.get("blurb"):
            intro += f'<p class="film-group-note">{txt(g["blurb"])}</p>\n'
        if g.get("style"):
            intro += f'<p class="film-group-style">{txt(g["style"])}</p>\n'
        parts.append(f'<section class="film-group" id="{attr(gid)}">\n'
                     f'<h2 class="film-group-h">{txt(gtitle)}</h2>\n{intro}'
                     + "".join(card(f) for f in gfilms) + "</section>\n")
    if sorted(seen) != sorted(f["id"] for f in films):
        sys.exit("films.json: groups must list each film exactly once")
    toc.append('<li class="toc-group"><a href="#credits">Credits</a></li>')
    return "".join(toc), "\n" + "".join(parts)


def build(text, data):
    films = data["films"]
    groups = data.get("groups", [])
    if groups == []:
        toc = "".join(f'<li><a href="#{attr(f["id"])}">{txt(f["title"])}</a></li>' for f in films) + '<li><a href="#credits">Credits</a></li>'
        body = "\n" + "".join(card(f) for f in films)
    else:
        toc, body = grouped_body(films, groups)
    if "credits" in data:
        creds = data["credits"]
        if not isinstance(creds, list) or any(
                not isinstance(c, dict) or not isinstance(c.get("label"), str)
                or not isinstance(c.get("text"), str) for c in creds):
            sys.exit("films.json: credits must be a list of label and text strings")
        credits = ("".join(f'<p class="small">{txt(c["label"])}: {c["text"]}</p>\n' for c in creds) if creds else
                   "".join(f'<p class="small">{txt(f["title"])}: {f["credits"]}</p>\n' for f in films))
    else:
        credits = "".join(f'<p class="small">{txt(f["title"])}: {f["credits"]}</p>\n' for f in films)
    body += ('<footer>\n<h2 id="credits">Credits</h2>\n' + credits
             + '<p class="small">Not affiliated with or endorsed by any person or company named or shown.</p>\n'
             + '<p class="small">On behalf of ChimericLabs.</p>\n</footer>\n')
    text = fill(text, "toc", toc)
    text = fill(text, "count", WORDS[len(films)].capitalize() if len(films) < len(WORDS) else str(len(films)))
    text = fill(text, "films", body)
    for tag in ('name="description"', 'property="og:description"'):  # share.py reads og:description first
        text = re.sub(rf'(<meta {tag} content=")[^"]*(">)',
                      lambda m: m.group(1) + attr(data["description"]) + m.group(2), text, count=1)
    return text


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
            value = f[key]
            try:
                good = (not isinstance(value, bool) and isinstance(value, (int, float))
                        and math.isfinite(value) and value > 0)
            except OverflowError:  # json keeps integer precision; math.isfinite needs a float
                good = False
            if not good:
                sys.exit(f"films.json: film {fid} field {key} must be a positive number")
        for key in ("kicker", "note", "toc"):
            if key in f and not isinstance(f[key], str):
                sys.exit(f"films.json: film {fid} field {key} must be a string")
        if "link" in f and not (isinstance(f["link"], (list, tuple)) and len(f["link"]) == 2
                                and all(isinstance(part, str) for part in f["link"])):
            sys.exit(f"films.json: film {fid} field link must be [href, label]")
        for key in ("mp4", "poster"):
            try:
                target = (DIR / f[key]).resolve()
                inside = target.is_relative_to(Path(ROOT).resolve())
            except (OSError, ValueError, RuntimeError):
                sys.exit(f'{fid}: {key} {f[key]} is not a valid path')
            if not inside:
                sys.exit(f'{fid}: {key} {f[key]} is outside the repo')
            if not target.is_file():
                sys.exit(f'{fid}: {key} {f[key]} is missing')
    film_ids = [f["id"] for f in data["films"]]
    duplicate = sorted({i for i in film_ids if film_ids.count(i) > 1})
    if duplicate:
        sys.exit(f"films.json: duplicate film id {duplicate[0]}")
    if "credits" in film_ids:
        sys.exit('films.json: film id "credits" collides with the credits anchor')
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
