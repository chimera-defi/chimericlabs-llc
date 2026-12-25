# ChimericLabs LLC

Portfolio, research, film and design-system site for ChimericLabs LLC, published with GitHub Pages.

## Live Site

[GitHub Pages](https://chimericlabs.xyz/)

## Portfolio References

- https://www.sharedstake.org/
- https://github.com/chimera-defi/sharedtools-index
- https://github.com/chimera-defi/token-reduce-skill
- https://github.com/chimera-defi/specforge

## Local preview

From the checkout root, first download the DispatchBench report and mirror the eth2-quickstart articles. Both are generated on deploy and are not in git, so local links to `/dispatchbench/` and `/research/eth2/` need them:

```sh
mkdir -p dispatchbench
curl -fsSL --retry 3 https://raw.githubusercontent.com/chimera-defi/dispatchbench/main/results/report/page.html -o dispatchbench/index.html
curl -fsSL --retry 3 https://raw.githubusercontent.com/chimera-defi/dispatchbench/main/results/report/ergo.html -o dispatchbench/ergo.html
python3 scripts/mirror_eth2_articles.py --out research/eth2
```

Then serve the directory from the checkout root (the page scripts are ES modules, so opening the file directly will not load them) and open `http://localhost:8000/`:

```sh
python3 -m http.server 8000
```

The scripts need Python 3.11 or newer (they use `datetime.UTC`); the Pages workflow uses the runner's `python3`.

Run `python3 scripts/share.py check .` from the checkout root to check share tags
and cards. The Pages workflow stages `_site` without `page.src.html` templates
before checking links. Running the orphan check on the source tree includes
those unpublished templates.

## Research pages

`research.html` lists every article, newest first, with a date and one line each. Add a card there for each new page: the deploy runs `python3 scripts/check_orphans.py _site`, which fails when a page cannot be reached by links from the home page (`--report` shows who links to what). The DispatchBench page is pulled from the
[bench repo's main branch](https://github.com/chimera-defi/dispatchbench) on every deploy
and daily. To refresh now, run:

```sh
gh workflow run pages.yml -R chimera-defi/chimericlabs-llc
```

The workflow downloads both pages under `/dispatchbench/` (`index.html` and `ergo.html`); the local preview commands above fetch the same two files.

Four eth2-quickstart articles are mirrored into `/research/eth2/` on every deploy
and daily, with their styles and fonts served from `/research/eth2/assets/`, links between the
articles, and links back to the originals. Refresh them with
`gh workflow run pages.yml -R chimera-defi/chimericlabs-llc`. For a local preview,
the mirror command above writes them under `research/eth2/`; serve the site and open
`http://localhost:8000/research/eth2/ethereum-client-bakeoff/`.

## Deploy

Pushes to `main` deploy through GitHub Actions via `.github/workflows/pages.yml`.

## Refreshing pages built from the server

- Scheduled jobs on `/research/wren/jobs/`: run `python3 scripts/check_wren_jobs.py` on the server. It lists jobs missing from the page or gone from the host, and exits 1 on a difference. Fix the page by hand, then rerun.
- `/research/building/`: run `python3 scripts/build_building_page.py`. It reads `research/data/` and the token figures in `research/token-usage/data.json`; the token-usage refresh (`scripts/token-usage/refresh.sh`, in `research/token-usage/README.md`) writes both.
