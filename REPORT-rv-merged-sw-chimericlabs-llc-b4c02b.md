# Review: 9f6d50ffae..HEAD on lane/rv-merged-sw-chimericlabs-llc-b4c02b-swarm

Asked thing: done. Three fail-closed fixes plus the wedding credit are present. I fixed a remaining gap in the portfolio guard (commit 1bb9a4ee): fetch() still accepted mistyped description, language, stargazers_count and updated_at; it now validates every field it writes (null description/language allowed).

Validator old/new grids (base 9f6d50ffae vs HEAD):
- portfolio_inventory.fetch: changed answers only for mistyped id/name/html_url/archived/fork/size (base accepted 7, or crashed TypeError on string size; HEAD rejects ValueError). My fix adds the other 4 FIELDS. Missing keys/non-list unchanged.
- snapshot_weekly.read_usage: missing CLI/timeout/permission changed from uncaught FileNotFoundError/TimeoutExpired/PermissionError to SystemExit with message; both exited 1 and wrote no CSV. Nonzero exit with stdout and empty stdout unchanged.
- hoverboard.framePreview: accept/reject grid unchanged (base also threw TypeError for missing methods); error type/message changed and HEAD no longer mutates cam.position before throwing when lookAt/updateMatrixWorld is missing.
- games HTML/Notices: no validator touched; adds external link https://openai.com/index/surprising-agent-behavior-in-eim1/ in pages and Notices.txt; no address, user or key file added.

Tests run (whole files):
- node scripts/test_hoverboard_frame.mjs && node scripts/test_ride.mjs (pass)
- uv run --frozen python scripts/token-usage/test_snapshot_weekly.py (5 pass)
- node scripts/test_portfolio.mjs (pass)
- uvx --with pytest --with pillow python -m pytest -q -p no:cacheprovider tests/test_coverage.py tests/test_security.py tests/test_edge_cases.py: 153 pass, 1 fail (test_codex_split_raises_when_zstd_fails_instead_of_returning_empty; host has no zstd, unrelated).
Broken-case runs: fake gh --write (base wrote string id and exit 0; HEAD exit 1); PATH=/nonexistent snapshot CLI (base traceback exit 1; HEAD clean SystemExit exit 1).
Not run: full suite via boxrun (no code change needed for base commits beyond fix; report-only branch); games pages not visually tested.
VERDICT: land, fixes are sound and the portfolio gap is fixed here (1bb9a4ee).
