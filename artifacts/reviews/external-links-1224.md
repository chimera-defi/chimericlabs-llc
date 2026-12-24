# External links audit — 2026-12-24

Scope: `*.html` at repo root and `research/**/*.html` (42 pages; skipped `watch/`, `mirror/`, `assets/`, `_site/`). Every `http://`/`https://` `href` was checked once per unique target (fragments ignored for the request) with sequential GET requests, 1 s apart, following redirects; hosts were stopped on 403/429 (none had further queued links). Only 404/410/DNS results are listed below.

- 42 pages, 722 external href occurrences, 696 unique fetch targets
- 674 × 200, 2 × 202, 6 × 404, 4 × DNS (dead targets: 10)
- Not listed (not dead or not verifiable): 5 × 403, 1 × 429, 2 × timeout, 1 × 500, 1 × 503

Note: `https://fonts.googleapis.com` and `https://fonts.gstatic.com` are `<link rel="preconnect">` origin hints, not navigational links; their bare roots return 404 by design, so no replacement is suggested.

| Page:line | URL | Status | Working replacement (if certain) |
| --- | --- | --- | --- |
| index.html:15 | https://fonts.googleapis.com | 404 |  |
| index.html:16 | https://fonts.gstatic.com | 404 |  |
| portfolio.html:15 | https://fonts.googleapis.com | 404 |  |
| portfolio.html:16 | https://fonts.gstatic.com | 404 |  |
| portfolio.html:329 | https://www.sharedtools.org/ | DNS |  |
| portfolio.html:614 | https://sharedtools.org | DNS |  |
| research.html:15 | https://fonts.googleapis.com | 404 |  |
| research.html:16 | https://fonts.gstatic.com | 404 |  |
| research/abc/claim/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/abc/claim/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/abc/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/abc/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/abc/pillars/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/abc/pillars/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/abc/primes/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/abc/primes/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/agent-swarm-speed/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/agent-swarm-speed/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/claude-v-neon-film/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/claude-v-neon-film/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/ethereum-keys/index.html:1071 | https://ethereum.org/en/roadmap/pq-security/ | 404 | https://ethereum.org/roadmap/security/quantum-resistance/ |
| research/filmkit/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/filmkit/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/filmkit/stickers/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/filmkit/stickers/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/ghibli-claude/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/ghibli-claude/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/lane-bench/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/lane-bench/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/meshproof/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/meshproof/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/routers/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/routers/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/routers/index.html:221 | https://openagents.com/docs/agents/x402 | 404 |  |
| research/routers/index.html:230 | https://portkey.ai/features/ai-gateway | 404 |  |
| research/routers/index.html:230 | https://portkey.ai/pricing | 404 |  |
| research/routers/index.html:490 | https://arcrouter.co | DNS |  |
| research/routers/index.html:495 | https://docs.genkaku.app/ | DNS |  |
| research/screenshots/index.html:152 | https://www.sharedtools.org/ | DNS |  |
| research/sha256-search-cost/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/sha256-search-cost/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/sha256/index.html:10 | https://fonts.googleapis.com | 404 |  |
| research/sha256/index.html:11 | https://fonts.gstatic.com | 404 |  |
| research/trading-bot-contract/index.html:15 | https://fonts.googleapis.com | 404 |  |
| research/trading-bot-contract/index.html:16 | https://fonts.gstatic.com | 404 |  |
| research/trading-bot-contract/page.src.html:20 | https://fonts.googleapis.com | 404 |  |
| research/trading-bot-contract/page.src.html:21 | https://fonts.gstatic.com | 404 |  |
