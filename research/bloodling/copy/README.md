# Bloodling article sources

Words: `copy.md`. Numbers: `data.json`. Layout: `page.html`. `../index.html` is built, do not edit it.

1. Add the reinforcement learning score: set `rl` in `data.json` to `{"solved": N, "of": N, "before": N, "source": "SCORES.md"}`.
2. Refresh the other numbers: `python3 make.py <blood-finetune checkout>`. Without a path it only rebuilds.
3. Post links: set `url` in `posts` in `data.json` when each one is up. A null url shows nothing.
4. From the repo root: `python3 scripts/share.py apply .`, then restore the unrelated pages it touches.
