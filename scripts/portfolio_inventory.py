#!/usr/bin/env python3
"""Last-known-good public repo inventory for portfolio.html and the homepage count (issue 302).
  python3 scripts/portfolio_inventory.py --write   fetch GitHub, rewrite snapshot, noscript list and homepage count
  python3 scripts/portfolio_inventory.py --check   snapshot, noscript list and homepage count agree (CI)
Same rule as the page: owner repos, not forks, size > 0, minus the excluded ids."""
import datetime as dt
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from check_orphans import inside_root
from share import write_inside

OWNER = "chimera-defi"
EXCLUDED = {989444924}
FIELDS = ("id", "name", "description", "language", "archived", "stargazers_count", "updated_at", "html_url")
SNAP = re.compile(r'(<script type="application/json" id="repo-snapshot">)(.*?)(</script>)', re.DOTALL)
LIST = re.compile(r'(<!--inventory-list-->)(.*?)(<!--/inventory-list-->)', re.DOTALL)
HOME = re.compile(r'(<div class="band-ro">)(\d+)(</div>\s*<div class="fl-label band-cap">Original public repos on GitHub)')

def fetch():
    rows, page = [], 1
    while True:
        chunk = json.loads(subprocess.check_output(
            ["gh", "api", f"users/{OWNER}/repos?type=owner&sort=updated&per_page=100&page={page}"]))
        if not isinstance(chunk, list) or not all(isinstance(r, dict) and all(k in r for k in FIELDS + ("fork", "size")) for r in chunk):
            raise ValueError(f"GitHub returned an unexpected payload on page {page}")
        for r in chunk:
            if not (isinstance(r.get("name"), str) and isinstance(r.get("html_url"), str)
                    and isinstance(r.get("archived"), bool) and isinstance(r.get("fork"), bool)
                    and isinstance(r.get("size"), int) and not isinstance(r.get("size"), bool)
                    and isinstance(r.get("id"), int) and not isinstance(r.get("id"), bool)
                    and (r.get("description") is None or isinstance(r.get("description"), str))
                    and (r.get("language") is None or isinstance(r.get("language"), str))
                    and isinstance(r.get("stargazers_count"), int) and not isinstance(r.get("stargazers_count"), bool)
                    and isinstance(r.get("updated_at"), str)):
                raise ValueError(f"GitHub returned an unexpected payload on page {page}")
        rows += chunk
        if len(chunk) < 100: break
        page += 1
    return [{k: r[k] for k in FIELDS} for r in rows if not r["fork"] and r["size"] > 0 and r["id"] not in EXCLUDED]

def safe_href(value):
    try:
        return value if isinstance(value, str) and urlsplit(value).scheme.lower() == "https" else ""
    except ValueError:
        return ""


def noscript(repos):
    items = []
    for r in repos:
        if r["archived"]:
            continue
        name = html.escape(r["name"])
        href = safe_href(r["html_url"])
        items.append(f'<li><a href="{html.escape(href)}">{name}</a></li>' if href else f"<li>{name}</li>")
    return f'<noscript><ul>{"".join(items)}</ul></noscript>'

def load(text):
    m = SNAP.search(text)
    if not m:
        sys.exit("portfolio.html: repo-snapshot block is missing")
    try:
        snap = json.loads(m.group(2))
    except ValueError as error:
        sys.exit(f"portfolio.html: repo-snapshot is not valid JSON: {error}")
    if not isinstance(snap, dict) or not isinstance(snap.get("repos"), list):
        sys.exit("portfolio.html: repo-snapshot has no repos list")
    as_of = snap.get("as_of")
    if not isinstance(as_of, str) or not as_of:
        sys.exit("portfolio.html: repo-snapshot has no as_of date")
    for i, repo in enumerate(snap["repos"]):
        bad_size = isinstance(repo, dict) and "size" in repo and (not isinstance(repo.get("size"), int) or isinstance(repo.get("size"), bool))
        bad_fork = isinstance(repo, dict) and "fork" in repo and not isinstance(repo.get("fork"), bool)
        if (not isinstance(repo, dict) or not isinstance(repo.get("name"), str)
                or not isinstance(repo.get("html_url"), str) or not isinstance(repo.get("archived"), bool)
                or not isinstance(repo.get("id"), int) or isinstance(repo.get("id"), bool)
                or not (repo.get("description") is None or isinstance(repo.get("description"), str))
                or not (repo.get("language") is None or isinstance(repo.get("language"), str))
                or not isinstance(repo.get("stargazers_count"), int) or isinstance(repo.get("stargazers_count"), bool)
                or not isinstance(repo.get("updated_at"), str)
                or bad_size or bad_fork):
            sys.exit(f"portfolio.html: repo-snapshot entry {i} needs name, html_url, archived, an integer id, description, language, stargazers_count, updated_at and valid size/fork")
    return snap

def matched(pattern, text, name, label):
    m = pattern.search(text)
    if not m:
        sys.exit(f"{name}: {label} markers are missing")
    return m

def main(mode):
    if mode not in ("--write", "--check"):
        sys.exit("usage: portfolio_inventory.py [--check|--write]")
    p, h = "portfolio.html", "index.html"
    root = Path.cwd().resolve()
    pp, hp = Path(p), Path(h)
    if not inside_root(root, pp) or not inside_root(root, hp):
        sys.exit("portfolio_inventory: refusing to use files outside the site root")
    try:
        ptxt = pp.read_text(encoding="utf-8")
        htxt = hp.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f"portfolio_inventory: {error}")
    if not SNAP.search(ptxt) or not LIST.search(ptxt):
        sys.exit("portfolio.html: repo-snapshot or inventory-list markers are missing")
    if not HOME.search(htxt):
        sys.exit("index.html: homepage repo count marker is missing")
    if mode == "--write":
        try:
            repos = fetch()
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            sys.exit(f"portfolio_inventory: could not fetch repos: {error}")
        snap = {"as_of": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"), "repos": repos}
        matched(SNAP, ptxt, p, "repo-snapshot"); matched(LIST, ptxt, p, "inventory-list"); matched(HOME, htxt, h, "homepage count")
        ptxt = SNAP.sub(lambda m: m.group(1) + json.dumps(snap, separators=(",", ":")).replace("<", "\\u003c") + m.group(3), ptxt)
        ptxt = LIST.sub(lambda m: m.group(1) + noscript(repos) + m.group(3), ptxt)
        htxt = HOME.sub(lambda m: m.group(1) + str(len(repos)) + m.group(3), htxt)
        if not write_inside(root, pp, ptxt) or not write_inside(root, hp, htxt):
            sys.exit("portfolio_inventory: refusing to write outside the site root")
        print(f"snapshot {snap['as_of']}: {len(repos)} repos"); return 0
    snap = load(ptxt); repos = snap["repos"]; bad = []
    for i, repo in enumerate(repos):
        if repo.get("id") in EXCLUDED:
            bad.append(f"snapshot entry {i} is the excluded repo {repo.get('id')}")
        if repo.get("fork"):
            bad.append(f"snapshot entry {i} is a fork")
        size = repo.get("size")
        if isinstance(size, int) and size <= 0:
            bad.append(f"snapshot entry {i} has size {size}")
    if matched(LIST, ptxt, p, "inventory-list").group(2) != noscript(repos): bad.append("noscript list differs from snapshot")
    home = matched(HOME, htxt, h, "homepage count")
    try:
        n = int(home.group(2))
    except ValueError:
        sys.exit(f"{h}: homepage count is not a number")
    if n != len(repos): bad.append(f"homepage says {n}, snapshot has {len(repos)}")
    print("\n".join(bad) or f"ok: {len(repos)} repos as of {snap['as_of']}"); return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "--check"))
