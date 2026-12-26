# Agent Rules

<!-- SHARED_ATTRIBUTION_RULES_START -->
## Shared Attribution & Meta Learnings

- Commits carry the model's `Co-Authored-By` line and no session links; PR bodies name the model the same way.
- Never use placeholder model names; record the actual model used.
- Never push directly to `main`/`master`; use a feature branch and PR.
- Keep one task per PR for clear review and rollback.
- Verify before claiming complete: run relevant tests/lint/checks or explicitly note what was not run.
<!-- SHARED_ATTRIBUTION_RULES_END -->

## Public pages: contact and bylines

- Site contact address is `hello@chimericlabs.xyz` (Porkbun forward since 2026-11-30); don't put a personal inbox on a page.
- Article and note bylines end `on behalf of ChimericLabs`, not the GitHub handle. GitHub URLs keep `chimera-defi`.

- Devin: queue it on the devin lane, `swarm add --repo R --task T --lane devin` (or `swarm add FILE` with a brief); the old `devin-delegate` wrapper is retired, and raw `devin` is never called. Scope the task and include acceptance criteria; if Devin asks for clarification, ask Codex, then Claude, before a human.

## New pages and the Pages deploy check
- Agent fleet data files, their generators and refresh steps: `research/data/README.md`.

- Deploy Pages runs `python3 scripts/share.py check .` and `python3 scripts/check_orphans.py _site`. A new page needs a share card, tags and a link from the home page (add a card to `research.html`): run `python3 scripts/share.py cards .` then `python3 scripts/share.py apply .`, run `python3 scripts/share.py check .`, and commit the new `assets/cards/<slug>.jpg` and that page. `apply` also rewrites unrelated pages (drift): `git checkout origin/main --` those files so the PR stays small. (12-12: research/routers merged without a card and broke the deploy until a follow-up PR.)
