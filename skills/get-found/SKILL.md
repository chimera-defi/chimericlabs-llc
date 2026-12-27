---
name: get-found
description: Use when checking or improving how a static site is found by search engines and AI agents (sitemap, canonical, JSON-LD, feed, IndexNow, live audit, recurring search check).
---

# get-found: run the SEO pass and check the engines found us

## Run it on a site

```bash
python3 scripts/found.py apply SITE_DIR --base https://DOMAIN/ --repo .   # markup + sitemap URLs + feed.xml
python3 scripts/found.py --selftest                                        # one temp-dir test of apply
python3 scripts/found.py audit https://DOMAIN/                             # live-site check; exit 1 on problems
python3 scripts/found.py ping https://DOMAIN/ --key "$(cat KEY.txt)" --dry-run   # IndexNow, dry only
```

`apply` adds canonical, JSON-LD (Article under research/, else WebPage) and the RSS alternate link to pages lacking them, adds self-canonical pages to the sitemap, sets sitemap lastmod from git, and writes feed.xml from research/ pages. Run it on a build copy, not on sources. Feed dates fall back to the source file's first git commit (`--repo DIR`). `ping` without `--dry-run` really notifies IndexNow.

## Another site (walletradar)

`audit` and `ping` need only the URL. For `apply`, add `--name "Site Name" --feed-prefix blog/` (the folder that holds its articles). Run the script from a chimericlabs-llc checkout; it imports its sibling scripts.

## Then the agent's part

- WebSearch (not Google: confirm indexing in Search Console and Bing Webmaster) `site:DOMAIN`, the brand name, and 5 page topics; record hits in a dated table (date | query | hit url | snippet).
- Ask other agents (ChatGPT / Perplexity / Grok when available) the same topics; note whether the site is cited. Use an agent with no local context: a Codex run on the fleet host already knows the domain, fetches the pages itself and reports a false "cited" (seen 12-27). Count only what its searches return.
- Recheck every 3 h at first, doubling the gap while nothing changes, up to weekly; reset the gap on any change.

