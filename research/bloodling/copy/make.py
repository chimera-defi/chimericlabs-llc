#!/usr/bin/env python3
"""Rebuild ../index.html. usage: make.py [BLOOD_FINETUNE_DIR] (with a dir, data.json is made again first)"""
import html, json, os, pathlib, shutil, subprocess, sys

here = pathlib.Path(__file__).parent
kit = pathlib.Path(os.environ.get("WREN_KIT") or pathlib.Path.home() / ".claude/skills/wren/scripts/wren.py")
if not kit.is_file():
    sys.exit("rebuilding needs the Wren page kit, which is not in this repo: set WREN_KIT to its wren.py. The built ../index.html is committed.")
run = lambda *a: subprocess.run([sys.executable, "-I", *map(str, a)], check=True)
if len(sys.argv) > 1:
    run(here / "make_data.py", sys.argv[1])
run(kit, "build", here)
posts = json.loads((here / "data.json").read_text())["posts"]
links = "".join('<li><a href="%s">%s</a></li>' % (html.escape(p["url"]), html.escape(p["label"])) for p in posts if p["url"])
built = (here / "dist/index.html").read_text()
assert built.count("<!-- post-links -->") == 1
(here.parent / "index.html").write_text(built.replace("<!-- post-links -->", "<ul>%s</ul>" % links if links else ""))
shutil.rmtree(here / "dist")
print("built. Next, from the repo root: python3 scripts/share.py apply . , then restore the unrelated pages it touches")
