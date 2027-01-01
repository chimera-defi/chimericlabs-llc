#!/usr/bin/env python3
"""Rebuild ../index.html. usage: make.py [BLOOD_FINETUNE_DIR] (with a dir, data.json is made again first)"""
import html, json, os, pathlib, re, shutil, subprocess, sys
from urllib.parse import urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "scripts"))
from safe_write import check_input, write_text  # noqa: E402

here = pathlib.Path(__file__).parent
kit = pathlib.Path(os.environ.get("WREN_KIT") or pathlib.Path.home() / ".claude/skills/wren/scripts/wren.py")
if not kit.is_file():
    sys.exit("rebuilding needs the Wren page kit, which is not in this repo: set WREN_KIT to its wren.py. The built ../index.html is committed.")
run = lambda *a: subprocess.run([sys.executable, "-I", *map(str, a)], check=True)
if len(sys.argv) > 1:
    run(here / "make_data.py", sys.argv[1])
run(kit, "build", here)
posts = json.loads(check_input(here / "data.json").read_text())["posts"]
def post_href(url):
    if not isinstance(url, str):
        sys.exit(f"posts url {url!r} is not a link")
    try:
        u = urlsplit(url)
    except ValueError:
        sys.exit(f"posts url {url!r} is not a link")
    if u.scheme not in ("http", "https") or not u.netloc or "@" in u.netloc:
        sys.exit(f"posts url {url!r} is not a plain http(s) link")
    return url
links = "".join('<li><a href="%s">%s</a></li>' % (html.escape(post_href(p["url"])), html.escape(p["label"])) for p in posts if p["url"])
built = (here / "dist/index.html").read_text()
assert built.count("<!-- post-links -->") == 1
assert built.count('<script type="application/json" id="d">') == 1
open_tag = '<script type="application/json" id="d">'
start = built.index(open_tag) + len(open_tag)
i, quote = start, None
while i < len(built):
    c = built[i]
    if quote:
        if c == "\\":
            i += 2
            continue
        if c == quote:
            quote = None
    elif c in "\"'":
        quote = c
    elif built[i:i + 8].lower() == "</script":
        break
    i += 1
if built[i:i + 8].lower() != "</script":
    sys.exit("the data block has no closing script tag")
body = built[start:i]
page = built[:start] + body.replace("<", r"\u003c") + built[i:]
write_text(here.parent / "index.html", page.replace("<!-- post-links -->", "<ul>%s</ul>" % links if links else ""))
shutil.rmtree(here / "dist")
print("built. Next, from the repo root: python3 scripts/share.py apply . , then restore the unrelated pages it touches")
