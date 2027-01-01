# Bloodling article sources

Rebuilding needs the Wren page kit (`wren.py`), which is not in this repo; point `WREN_KIT` at it if it is not under `~/.claude/skills/wren/`. The built page is committed, so reading or serving it needs nothing.

Words: `copy.md`. Numbers: `data.json`. Layout: `page.html`. `../index.html` is built, do not edit it.

1. Change the reinforcement learning score: edit `rl` in `data.json` to `{"solved": N, "of": N, "before": N, "control": N, "source": "SCORES.md"}`.
2. Refresh the other numbers: `python3 make.py <blood-finetune checkout>`. Without a path it only rebuilds.
3. Post links: set `url` in `posts` in `data.json` when each one is up. A null url shows nothing.
4. From the repo root: `python3 scripts/share.py apply .` and `python3 scripts/seo.py apply`, then restore the unrelated pages they touch.
