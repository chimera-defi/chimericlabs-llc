#!/usr/bin/env python3
"""found.py apply SITE_DIR --base URL [--repo DIR] | audit BASE_URL | ping BASE_URL --key KEY [--dry-run] | --selftest"""
import argparse, json, posixpath, re, subprocess, sys, tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import format_datetime
from html import escape
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
sys.path.insert(0, str(Path(__file__).parent))
from check_orphans import has_meta_refresh, inside_root  # noqa: E402
from safe_write import check_input, write_text  # noqa: E402
from seo import Metadata  # noqa: E402
from share import meta_map, pages, write_inside  # noqa: E402
BOTS = ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot")
HEAD_REGION = re.compile(r'''<!--.*?(?:-->|\Z)|<script\b(?:[^>'"]|'[^']*'|"[^"]*")*>.*?(?:</script\s*>|\Z)|<style\b(?:[^>'"]|'[^']*'|"[^"]*")*>.*?(?:</style\s*>|\Z)|</head\s*>''', re.S | re.I)
def head_close(src):
    for m in HEAD_REGION.finditer(src):
        if m.group(0).lstrip()[:6].lower() == "</head":
            return m
    return None
def head_of(src):
    m = head_close(src)
    if m is None:
        return src, ""
    return src[:m.start()], src[m.end():]
SM = "http://www.sitemaps.org/schemas/sitemap/0.9"
RSSALT = re.compile(r"""<link\b(?=[^>]*\brel\s*=\s*["'][^"']*alternate[^"']*["'])(?=[^>]*type\s*=\s*["']application/rss\+xml["'])[^>]*>""", re.I)
LDJSON = re.compile(r"""<script\b[^>]*type\s*=\s*["']application/ld\+json["'][^>]*>""", re.I)
DATASET_LD = re.compile(r"""<script\b[^>]*\bid\s*=\s*["']?dataset-ld["']?[^>]*>""", re.I)
DATASET_FILES = {
    "research/lane-bench": ("data.json", "lane_bench.tsv"),
    "research/image-model-bench": (
        "code/concurrency_results.json", "code/film-frames-ledger.json", "code/models.csv", "code/models.json",
        "code/recheck.json", "code/ref_results.json", "code/results.json", "code/results2.json",
        "code/results3.json", "code/results4.json", "code/results5.json", "code/results6.json", "code/scores.json",
    ),
    "research/video-model-bench": (
        "code/native_resolution.json", "code/prompts.json", "code/video_results.json", "code/video_scores.json",
    ),
    "research/inference-prices": ("../data/prices.csv",),
    "research/routers": (
        "../data/prices.csv", "../data/swarm_daily.csv", "../data/swarm_failures.csv", "../meshproof/data.json",
    ),
    "research/agent-swarm-map": (
        "data/commits.js", "data/data.js", "data/flow.js", "data/places.js", "data/replay.js", "data/work.js",
    ),
}
MIME = {".json": "application/json", ".csv": "text/csv", ".tsv": "text/tab-separated-values",
        ".js": "application/javascript", ".geojson": "application/geo+json", ".ndjson": "application/x-ndjson"}
def dataset_payload(p, root, url, base, head, name, when):
    meta = page_meta(head)
    desc = meta.meta.get("description") or meta.headline or p.stem
    dist = []
    for rel in DATASET_FILES.get(p.parent.relative_to(root).as_posix(), ()):
        target = (p.parent / rel).resolve()
        if target.is_file() and inside_root(root, target):
            dist.append({"@type": "DataDownload", "contentUrl": urljoin(url, rel),
                         "encodingFormat": MIME.get(target.suffix.lower(), "application/octet-stream")})
    payload = {"@context": "https://schema.org", "@type": "Dataset", "name": meta.headline or p.stem,
               "description": desc, "url": url,
               "creator": {"@type": "Organization", "name": name, "url": base}}
    if when:
        payload["dateModified"] = when
    if dist:
        payload["distribution"] = dist
    return payload

def page_meta(head):
    meta = Metadata(head)
    meta.meta = {k.lower(): v for k, v in meta.meta.items()}
    return meta
def noindex(head):
    return any(re.search(r"\bnoindex\b", v or "", re.I) for k, v in meta_map(head).items() if k.lower() == "robots")
def canonical(head):
    return Metadata(head).url
def page_url(base, root, p):
    return base.rstrip("/") + "/" + p.relative_to(root).as_posix().removesuffix("index.html")
def repo_root(site_dir):
    try:
        top = subprocess.run(["git", "-C", str(site_dir), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=15)
        return Path(top.stdout.strip()) if top.returncode == 0 else Path(site_dir)
    except (OSError, subprocess.SubprocessError):
        return Path(site_dir)
def git_dates(repo):
    cache = {}
    def dates(rel):
        if rel not in cache:
            first = last = None
            try:
                rev = subprocess.run(["git", "-C", str(repo), "log", "--reverse", "--format=%aI", "--", rel], capture_output=True, text=True, timeout=60)
                lines = rev.stdout.split()
                first = lines[0] if lines else None
                last = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%aI", "--", rel], capture_output=True, text=True, timeout=60).stdout.strip() or None
            except (OSError, subprocess.SubprocessError):
                pass
            cache[rel] = (first, last)
        return cache[rel]
    return dates
def source_rel(repo, url, base):
    path = urlsplit(urljoin(base, urlsplit(url).path)).path.lstrip("/")
    if not path or path.endswith("/"):
        path += "index.html"
    path = posixpath.normpath(path)
    if (repo / path).is_dir():
        path = posixpath.normpath(posixpath.join(path, "index.html"))
    return path if inside_root(repo, repo / path) else None
def rss_date(value):
    if not value:
        return None
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        value += "T00:00:00Z"
    try:
        return format_datetime(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None
def indexable(root):
    for p in pages(root):
        src = p.read_text(encoding="utf-8", errors="replace")
        head, _ = head_of(src)
        if noindex(head) or has_meta_refresh(head):
            continue
        yield p, src, head
def apply_cmd(site_dir, base, repo_arg, name="ChimericLabs", prefix="research/"):
    root = Path(site_dir).resolve()
    base = base if base.endswith("/") else base + "/"
    repo = Path(repo_arg).resolve() if repo_arg else repo_root(root)
    dates = git_dates(repo)
    feed, missing, urls_seen = [], [], set()
    sitemap_path = root / "sitemap.xml"
    tree = ET.parse(check_input(sitemap_path)) if sitemap_path.exists() else None
    have = {n.text for n in tree.getroot().findall(f".//{{{SM}}}loc")} if tree is not None else set()
    for p, src, head in indexable(root):
        url = page_url(base, root, p)
        if url in urls_seen:
            continue
        urls_seen.add(url)
        canon = canonical(head)
        if canon and urljoin(url, canon) != url:
            continue  # canonical points elsewhere: not ours to list
        close = head_close(src)
        if not close:
            continue
        rel = source_rel(repo, url, base)
        first = last = None
        if rel:
            first, last = dates(rel)
        meta = page_meta(head)
        modified = meta.meta.get("article:modified_time") or last
        add = ""
        if not canon:
            add += f'<link rel="canonical" href="{escape(url)}">\n'
        head2 = head + add
        if not LDJSON.search(head2):
            kind = "Article" if url.removeprefix(base).startswith(prefix) else "WebPage"
            try:
                payload = page_meta(head2).schema(kind)
            except KeyError:
                payload = {"@context": "https://schema.org", "@type": kind, "url": url}
            payload["url"] = url  # self-canonical check passed; Metadata can miss a mixed-case rel
            if name != "ChimericLabs" and kind == "Article":  # seo.py's publisher is ours
                payload["publisher"] = payload["author"] = {"@type": "Organization", "name": name, "url": base}
            if kind == "WebPage":
                payload["name"] = page_meta(head2).headline or p.stem
            add += ('<script type="application/ld+json" id="seo-ld">' + json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c") + "</script>\n")
        if p.parent.relative_to(root).as_posix() in DATASET_FILES and not DATASET_LD.search(head2):
            payload = dataset_payload(p, root, url, base, head2, name, modified)
            add += ('<script type="application/ld+json" id="dataset-ld">' + json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c") + "</script>\n")
        if not RSSALT.search(head2):
            add += f'<link rel="alternate" type="application/rss+xml" href="{escape(base + "feed.xml")}">\n'
        if add:
            marked = src[:close.start()] + add + close.group() + src[close.end():]
            write_inside(root, p, marked)
            head, _ = head_of(marked)
        meta = page_meta(head)
        title = meta.headline or p.stem
        desc = meta.meta.get("description") or title
        when = meta.meta.get("article:published_time")
        if url.removeprefix(base).startswith(prefix):  # articles; video and demo pages stay in the sitemap only
            feed.append({"url": url, "title": title, "desc": desc, "when": when or first})
        if url not in have and meta.meta.get("description"):  # no description: not a page to submit
            have.add(url)
            missing.append(url)
    if tree is not None:
        root_el = tree.getroot()
        for entry in root_el.findall(f".//{{{SM}}}url"):
            loc = entry.find(f"{{{SM}}}loc")
            rel = source_rel(repo, loc.text, base) if loc is not None and loc.text else None
            last = dates(rel)[1] if rel else None
            if last:  # no git date: keep whatever is there
                for old in entry.findall(f"{{{SM}}}lastmod"):
                    entry.remove(old)
                mod = ET.Element(f"{{{SM}}}lastmod")
                mod.text = last
                entry.insert(list(entry).index(loc) + 1, mod)  # schema order: loc, lastmod, changefreq, priority
        existing = {n.text for n in root_el.findall(f".//{{{SM}}}loc")}
        for url in missing:
            if url in existing:
                continue
            entry = ET.SubElement(root_el, f"{{{SM}}}url")
            ET.SubElement(entry, f"{{{SM}}}loc").text = url
            rel = source_rel(repo, url, base)
            last = dates(rel)[1] if rel else None
            if last:
                ET.SubElement(entry, f"{{{SM}}}lastmod").text = last
        ET.register_namespace("", SM)
        write_text(sitemap_path, '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root_el, encoding="unicode") + "\n")
    known = sorted((i for i in feed if i["when"]), key=lambda i: i["when"], reverse=True)
    write_inside(root, root / "feed.xml", feed_xml(base, known + [i for i in feed if not i["when"]], root, name))
    return 0
def feed_xml(base, items, root, name):
    desc = name
    try:
        index = check_input(root / "index.html")
        meta = page_meta(head_of(index.read_text(encoding="utf-8", errors="replace"))[0])
        desc = meta.meta.get("description") or desc
    except (OSError, ValueError):
        pass
    body = "".join("<item><title>%s</title><link>%s</link><description>%s</description><guid>%s</guid>%s</item>\n" % (
        escape(i["title"]), escape(i["url"]), escape(i["desc"]), escape(i["url"]),
        ("<pubDate>%s</pubDate>" % rss_date(i["when"])) if rss_date(i["when"]) else "") for i in items)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f"<title>{escape(name)}</title><link>{escape(base)}</link><description>{escape(desc)}</description>\n"
            f"{body}</channel></rss>\n")
def _origin(url):
    try:
        u = urlsplit(url)
        port = u.port or (443 if u.scheme.lower() == "https" else 80)
        return u.scheme.lower(), (u.hostname or "").lower(), port
    except ValueError:
        return None


def same_origin(url, base):
    a, b = _origin(url), _origin(base)
    return a is not None and a == b


class _SameOriginRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        if not same_origin(target, req.full_url):
            raise ValueError(f"Refusing redirect outside the source origin: {target}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = build_opener(_SameOriginRedirectHandler())


def urlopen(req, timeout=None):
    return _opener.open(req, timeout=timeout)


def fetch(url, ua="found-audit/1.0", timeout=30):
    try:
        if urlsplit(url).scheme.lower() not in ("http", "https"):
            raise ValueError(f"Refusing to fetch non-http URL: {url}")
        with urlopen(Request(url, headers={"User-Agent": ua}), timeout=timeout) as r:
            final = getattr(r, "geturl", lambda: url)()
            if not same_origin(final, url):
                raise ValueError(f"Refusing redirect outside the source origin: {final}")
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        code = getattr(e, "code", None)
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        return (code if code else f"ERR:{type(e).__name__}"), body
def short(s, n=60):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"
def audit_cmd(base):
    base = base if base.endswith("/") else base + "/"
    status, text = fetch(base + "sitemap.xml")
    print(f"sitemap.xml {status}")
    if status != 200:
        return 1
    locs = [n.text.strip() for n in ET.fromstring(text).findall(".//{*}loc") if n.text]
    locs = [u for u in locs if same_origin(u, base)]
    def one(url):
        st, body = fetch(url)
        metas = {}
        for k, v in meta_map(body).items():
            metas.setdefault(k.lower(), v)
        t = re.search(r"<title>(.*?)</title>", body, re.S | re.I)
        lds = re.findall(r"""<script\b[^>]*type\s*=\s*["']application/ld\+json["'][^>]*>(.*?)</script>""", body, re.S | re.I)
        types = ",".join(sorted({m for ld in lds for m in re.findall(r'"@type"\s*:\s*"([^"]+)"', ld)})) or "-"
        h = re.search(r"<h1\b[^>]*>(.*?)</h1>", body, re.S | re.I)
        h1 = re.sub(r"<[^>]+>", " ", h.group(1)) if h else "-"
        nix = "noindex" if noindex(body) else ""
        desc = metas.get("description") or "-"
        canon = canonical(head_of(body)[0]) or "-"  # HTMLParser sees unquoted and multi-token rel
        og = metas.get("og:image") or "-"
        title = re.sub(r"<[^>]+>", "", t.group(1)).strip() if t else "-"
        print(f"{st} {url} title={short(title)} desc={short(desc)} canonical={short(canon)} og:image={short(og)} ld={short(types)} h1={short(h1)} {nix}")
        return st, bool(title and title != "-"), desc not in ("", "-"), canon not in ("", "-"), bool(nix)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(one, locs))
    bad = [url for url, row in zip(locs, rows) if row[0] != 200 or row[4] or not (row[1] and row[2] and row[3])]
    for name in ("robots.txt", "llms.txt", "llms-full.txt", "feed.xml"):
        st, _ = fetch(base + name)
        print(f"{name} {st}")
        if st != 200:
            bad.append(base + name)
    for bot in BOTS:
        st, _ = fetch(base, ua=bot)
        print(f"UA {bot} {st}")
        if st != 200:
            bad.append(f"{base} UA {bot}")
    print(f"audit: {len(locs)} pages fetched, {sum(1 for r in rows if r[0] == 200)} ok")
    if bad:
        print("problems: " + ", ".join(sorted(set(map(str, bad)))[:10]) + (" …" if len(set(bad)) > 10 else ""))
    return 1 if bad else 0
def ping_cmd(base, key, dry):
    base = base if base.endswith("/") else base + "/"
    parts = urlsplit(base)
    netloc = parts.netloc.rsplit("@", 1)[-1]  # userinfo in the base URL never reaches IndexNow
    base = parts._replace(netloc=netloc).geturl()
    status, text = fetch(base + "sitemap.xml")
    if status != 200:
        print(f"sitemap.xml {status}", file=sys.stderr)
        return 1
    locs = []
    for n in ET.fromstring(text).findall(".//{*}loc"):
        if n.text and n.text.strip() not in locs and same_origin(n.text.strip(), base):
            locs.append(n.text.strip())
    payload = {"host": urlsplit(base).netloc, "key": key, "keyLocation": base + key + ".txt", "urlList": locs[:10000]}
    if dry:
        shown = dict(payload, key="<redacted>", keyLocation=base + "<redacted>.txt")
        print(json.dumps(shown, indent=1))
        return 0
    req = Request("https://api.indexnow.org/indexnow", data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=30) as r:
            print(r.status, r.read()[:200])
            return 0 if r.status in (200, 202) else 1  # 202: accepted, key check pending
    except Exception as e:
        print("ping:", getattr(e, "code", e))
        return 1
def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="found-selftest-"))
    for d in ("research/a", "research/b"):
        (tmp / d).mkdir(parents=True)
    (tmp / "index.html").write_text('<!doctype html><html><head><title>Home — ChimericLabs</title><meta name="description" content="home"><link rel="canonical" href="https://example.test/"><script type="application/ld+json">{"@type":"WebPage"}</script></head><body></body></html>')
    (tmp / "research" / "a" / "index.html").write_text('<!doctype html><html><head><title>A</title><meta name="description" content="a"><meta property="article:published_time" content="2026-01-02"></head><body></body></html>')
    (tmp / "research" / "b" / "index.html").write_text('<!doctype html><html><head><title>B</title><meta name="description" content="b"><script type="application/ld+json">{"keep":"me"}</script></head><body></body></html>')
    (tmp / "sitemap.xml").write_text('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.test/</loc></url></urlset>')
    def snap():
        return {str(p.relative_to(tmp)): p.read_text(encoding="utf-8") for p in tmp.rglob("*") if p.is_file()}
    base = "https://example.test/"
    apply_cmd(tmp, base, None)
    once = snap()
    apply_cmd(tmp, base, None)
    twice = snap()
    problems = []
    if once != twice:
        problems.append("not idempotent")
    if '{"keep":"me"}' not in twice["research/b/index.html"]:
        problems.append("existing ld+json altered")
    if 'href="https://example.test/"' not in twice["index.html"] or '{"@type":"WebPage"}' not in twice["index.html"]:
        problems.append("existing tags altered")
    for name in ("sitemap.xml", "feed.xml"):
        try:
            ET.parse(tmp / name)
        except Exception:
            problems.append(name + " invalid XML")
    if "research/a/" not in twice.get("sitemap.xml", ""):
        problems.append("sitemap missing page")
    print("selftest: " + ("ok" if not problems else "; ".join(problems)))
    return 1 if problems else 0
def main():
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply"); a.add_argument("site_dir"); a.add_argument("--base", required=True); a.add_argument("--repo"); a.add_argument("--name", default="ChimericLabs"); a.add_argument("--feed-prefix", default="research/")
    u = sub.add_parser("audit"); u.add_argument("base_url")
    p = sub.add_parser("ping"); p.add_argument("base_url"); p.add_argument("--key", required=True); p.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    try:
        if args.cmd == "apply":
            sys.exit(apply_cmd(args.site_dir, args.base, args.repo, args.name, args.feed_prefix))
        if args.cmd == "audit":
            sys.exit(audit_cmd(args.base_url))
        sys.exit(ping_cmd(args.base_url, args.key, args.dry_run))
    except (OSError, ValueError, ET.ParseError) as e:
        print(f"found: {e}", file=sys.stderr)
        sys.exit(1)
if __name__ == "__main__":
    main()
