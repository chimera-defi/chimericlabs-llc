# Audit: chimericlabs-llc architecture (read-only)

Verdict: a checked-in static site whose deploy gate is a chain of Python
generators/validators run only in CI; it is coherent, but the link gate is
one-way and silently ignores broken internal links.

Architecture (250 words): There is no framework. HTML pages are committed at
the repo root and under `research/`, `watch/`, `demos/`. `.github/workflows/pages.yml`
is the whole pipeline: first it re-derives build outputs and fails on drift
(`build_meshproof.py --check` :33, `build_building_page.py --check` :36,
`build_filmkit_page.py --check` :39, `portfolio_inventory.py --check` :42,
share check :50). It then rsyncs the tree into `_site`, excluding dev files
(:55), pulls DispatchBench and mirrors eth2 articles (:57-66), regenerates
cards/share tags/watch pages with `share.py cards|apply|check` (:75-77), and
walks reachability with `check_orphans.py` (:80). It deploys, sleeps 45s
(:89), then re-deploys and probes live bytes (:98-100).

`share.py` is the largest component and treats each page's own text as the
source of truth: it parses titles/descriptions, builds 2:1 cards (PIL, or
headless Chrome for text cards), emits a `/watch/<slug>/<stem>/` page per
video, and injects og/twitter tags plus share bars. It sanitizes carried
markup (`clean_tag` :78) and writes atomically through `safe_write.py`, which
rejects symlinked parents (`refuse_symlinked_parent` :16) and replaces files
rather than following links. `check_orphans.py` BFS-walks `index.html` over
anchor/link/iframe hrefs, resolving site-relative and GitHub-Pages URLs, and
fails only when a page is unreachable.

Risk (concrete): `check_orphans.resolve()` returns `None` for both off-site
and missing targets (`check_orphans.py:101`), and `main()` only counts
reachable pages (`:128-148`). A typo'd internal href (e.g. a nav link to a
renamed page) therefore passes the deploy gate: the target is never added to
`pages`, so the link is indistinguishable from an external URL and no
dead-link error is printed. Only orphaned *pages* fail; broken *links* do
not, so a bad nav can ship green.
