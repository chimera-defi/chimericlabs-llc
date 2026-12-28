#!/usr/bin/env python3
"""Rebuild ../index.html. usage: make.py [BLOOD_FINETUNE_DIR] (with a dir, data.json is made again first)"""
import pathlib, shutil, subprocess, sys

here = pathlib.Path(__file__).parent
kit = pathlib.Path.home() / ".claude/skills/wren/scripts/wren.py"
run = lambda *a: subprocess.run([sys.executable, "-I", *map(str, a)], check=True)
if len(sys.argv) > 1:
    run(here / "make_data.py", sys.argv[1])
run(kit, "build", here)
shutil.copy(here / "dist/index.html", here.parent / "index.html")
shutil.rmtree(here / "dist")
print("built. Next, from the repo root: python3 scripts/share.py apply . , then restore the unrelated pages it touches")
