#!/usr/bin/env python3
"""Generate and validate the site's search metadata without rewriting its HTML."""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from html import escape
from html.parser import HTMLParser
from pathlib import Path

from check_orphans import has_meta_refresh, inside_root
from share import write_inside

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://chimericlabs.xyz/"
ORG = {"@type": "Organization", "name": "ChimericLabs", "url": BASE}
HEAD_END = re.compile(r"</head\s*>", re.IGNORECASE)
LD = re.compile(r"""<script\b(?=[^>]*\sid\s*=\s*(?:"seo-ld"|'seo-ld'|seo-ld(?=[\s>])))([^>]*)>(.*?)</script\s*>""", re.IGNORECASE | re.DOTALL)
ROBOTS = "# llms: https://chimericlabs.xyz/llms.txt"


class Metadata(HTMLParser):
    def __init__(self, head):
        super().__init__()
        self.title = ""
        self.in_title = False
        self.meta = {}
        self.url = ""
        self.feed(head)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "meta":
            key = attrs.get("name") or attrs.get("property")
            if key:
                self.meta[key.lower()] = attrs.get("content", "")
        elif tag == "link" and "canonical" in attrs.get("rel", "").lower().split():
            self.url = attrs.get("href", "")
    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
    def handle_data(self, data):
        if self.in_title:
            self.title += data
    @property
    def headline(self):
        return self.title.removesuffix(" — ChimericLabs")  # the site name is og:site_name, not the headline

    def schema(self, kind):
        result = {"@context": "https://schema.org", "@type": kind,
                  "url": self.url, "description": self.meta["description"],
                  "inLanguage": "en"}
        if kind == "Article":
            result.update(headline=self.headline, publisher=ORG, author=ORG)
            og_image = self.meta.get("og:image")
            if og_image:
                result["image"] = og_image
            if self.meta.get("article:published_time"):
                result["datePublished"] = self.meta["article:published_time"]
            if self.meta.get("article:modified_time"):
                result["dateModified"] = self.meta["article:modified_time"]
        else:
            result["name"] = self.headline if kind == "CollectionPage" else ORG["name"]
        if kind == "WebSite":
            home_org = dict(ORG, sameAs=["https://github.com/chimera-defi"], logo="https://chimericlabs.xyz/assets/cards/home.jpg")
            result = {"@context": result.pop("@context"), "@graph": [result, home_org]}
        return result

    def link(self):
        title = re.sub(r"([\\\[\]])", r"\\\1", re.sub(r"\s+", " ", self.headline).strip())
        url = re.sub(r"\s+", " ", self.url).strip()
        desc = re.sub(r"\s+", " ", self.meta["description"]).strip()
        return f"- [{title}]({url}): {desc}"


def read(path):
    if not inside_root(ROOT, path):
        raise ValueError(f"refusing to read outside the site root: {path}")
    return path.read_bytes().decode("utf-8")


def write(path, content):
    if path.exists() and read(path) == content:
        return
    if not write_inside(ROOT, path, content):
        raise ValueError(f"refusing to write outside the site root: {path}")


def run(apply):
    try:
        return check_or_apply(apply)
    except (OSError, ValueError, KeyError, ET.ParseError) as error:
        print(f"seo: {error}", file=sys.stderr)
        return 1


def check_or_apply(apply):
    paths = [p for p in sorted(ROOT.glob("research/*/index.html")) + [ROOT / "research/wren/jobs/index.html"]
             if inside_root(ROOT, p)]
    llms = ROOT / "llms.txt"
    sitemap = ROOT / "sitemap.xml"
    robots = ROOT / "robots.txt"
    urls = {BASE + path.parent.relative_to(ROOT).as_posix() + "/" for path in paths
            if not has_meta_refresh(read(path))}  # redirect stubs stay out of the sitemap
    urls.update({BASE, BASE + "research.html", BASE + "portfolio.html"})
    xml = read(sitemap)
    missing = urls - {node.text for node in ET.fromstring(xml).findall("./{*}url/{*}loc")}
    rules = read(robots)
    entries = "".join(f"  <url>\n    <loc>{escape(url)}</loc>\n    <changefreq>monthly</changefreq>\n"
                      "    <priority>0.6</priority>\n  </url>\n" for url in sorted(missing))
    if apply and entries and "</urlset>" not in xml:
        raise ValueError("sitemap.xml has no </urlset> to append entries before")
    articles, errors, studio = [], [], {}
    for path in [ROOT / "index.html", ROOT / "research.html", ROOT / "portfolio.html", *paths]:
        # Token usage is rebuilt nightly by scripts/token-usage/front_page.py. Only check its URL in the sitemap.
        if path == ROOT / "research/token-usage/index.html":
            articles.append(Metadata(HEAD_END.split(read(path), maxsplit=1)[0]).link())  # listed in llms.txt, no ld block
            continue
        source = read(path)
        head, tail = HEAD_END.split(source, maxsplit=1)
        meta = Metadata(head)
        # Redirect stubs have no article metadata, but their routes belong in the sitemap.
        if has_meta_refresh(head):
            continue
        if path.parent != ROOT:
            kind = "Article"
            articles.append(meta.link())
        else:
            studio[path.name] = meta
            if path.name == "portfolio.html":
                continue
            kind = "WebSite" if path.name == "index.html" else "CollectionPage"
        expected = meta.schema(kind)
        if apply:
            payload = json.dumps(expected, ensure_ascii=False).replace("<", r"\u003c")
            block = f'<script type="application/ld+json" id="seo-ld">{payload}</script>'
            close = HEAD_END.search(source).group()
            first = LD.search(head)
            if first:
                stripped = LD.sub("", head)
                pos = first.start()
                updated = stripped[:pos] + block + stripped[pos:]
            else:
                updated = head + block + "\n"
            write(path, updated + close + tail)
        else:
            matches = LD.findall(head)
            try:
                valid = (len(matches) == 1 and
                         re.search(r"""\stype\s*=\s*["']application/ld\+json["']""", matches[0][0]) and
                         json.loads(matches[0][1]) == expected)
            except ValueError:
                valid = False
            if not valid:
                errors.append(f"{path.relative_to(ROOT)}: missing or incorrect seo-ld")
    blurb = re.sub(r"\s+", " ", studio['index.html'].meta['description']).strip()
    listing = "\n".join(["# ChimericLabs", "", f"> {blurb}",
                         "", "## Research", "", *articles, "", "## Studio", "",
                         studio["index.html"].link(), studio["portfolio.html"].link(), "",
                         "## Feeds", "", "- [Sitemap](https://chimericlabs.xyz/sitemap.xml)",
                         "- [Feed](https://chimericlabs.xyz/feed.xml)",
                         "- [Full text](https://chimericlabs.xyz/llms-full.txt)", ""])
    if apply:
        write(llms, listing)
        write(sitemap, xml.replace("</urlset>", entries + "</urlset>", 1))
        if ROBOTS not in rules.splitlines():
            write(robots, rules + ("" if rules.endswith("\n") else "\n") + ROBOTS + "\n")
        return 0
    if not llms.exists() or read(llms) != listing:
        errors.append("llms.txt: missing or out of date")
    errors.extend(f"sitemap.xml: missing {url}" for url in sorted(missing))
    if ROBOTS not in rules.splitlines():
        errors.append("robots.txt: missing llms.txt comment")
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print(f"SEO check passed ({len(articles)} articles).")
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["apply", "check"])
    sys.exit(run(parser.parse_args().command == "apply"))
