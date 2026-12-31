VERDICT: land

PR 935 review (head 2017b85a7849ffef2943ada714fba094d44a906e, base origin/main ac42f18d = merge-base).

PASS claims, each with the test that showed it and what it does NOT cover:
1. Only expected files change: `git diff origin/main...2017b85a --name-only` = assets/blood-board/blood-board-film.{jpg,mp4}, portfolio.html, watch/portfolio/blood-board-film/{index.html,card.jpg} — exactly the film, the portfolio card and the watch page. Does NOT cover files outside git (e.g. untracked build output) or PRs stacked on other branches.
2. mp4 sha256 matches brief: `sha256sum assets/blood-board/blood-board-film.mp4` = 2c89bae4672e94902d4e1bb9397c6357e4940bcbdd897b0345b7f0045e18d703. Does NOT cover integrity of the jpg/card.jpg beyond existence and dims.
3. Nothing else on portfolio.html changed: single hunk, 11 insertions only inside the blood-board card (video + share bar); `git diff origin/main...HEAD -- portfolio.html | grep -c '^@@'` = 1, all + lines. Does NOT cover restyles or ordering of other cards (none touched).
4. Links and paths resolve: python link-walk over href/src/poster in both changed HTML files found no missing new links; `portfolio.html#blood-board` id exists (portfolio.html:186); watch page breadcrumb ../../../portfolio.html#blood-board resolves; poster/assets files exist; card.jpg?v=4009c6c8 equals sha1(card.jpg)[:8] per scripts/share.py:316 (4009c6c8). Pre-existing misses (dispatchbench/, research/eth2/ethereum-client-bakeoff/, ${href}) reproduce on origin/main:portfolio.html, so not PR-caused. Does NOT cover external live URLs (x.com intent links assumed well-formed; not fetched) or anchor targets inside JS-driven sections.
5. Media metadata matches declared attrs: ffprobe mp4 = 1080x1350 = og:video width/height and video attrs; poster jpg 1080x1350; card.jpg 1200x600 = og:image width/height. Duration 37.4s (no declared length to contradict). Does NOT cover encode quality, playback, audio track.
6. Conventions match existing watch pages: head/share:meta/share:bar/film classes identical in shape to watch/games/foundry/index.html; share:bar video pattern exists in games/index.html:153; `python3 scripts/share.py check .` = "share tags ok on 146 pages". Does NOT cover visual diff, screenshot checks, or the Pages deploy check.
7. No secrets or new external hosts: hosts in the diff = chimericlabs.xyz (self), x.com (existing share convention), fonts.googleapis/gstatic preconnect (every watch page has it), w3.org only inside the data: icon xmlns; github.com link pre-existing untouched. Text diff scanned for key-like strings: none. Does NOT cover secrets hidden inside the mp4/jpg binaries (media not scanned byte-level for embedded payloads).

Not run: full test suites, `python3 scripts/check_orphans.py _site` (needs _site build), screenshot/lint passes.

VERDICT: land — one reason: every briefed check (file scope, mp4 hash, link/path resolution, portfolio.html scope, secrets/hosts) passed with matching conventions; commands: git diff origin/main...2017b85a --name-only; sha256sum assets/blood-board/blood-board-film.mp4; ffprobe dims; python link-walk; python3 scripts/share.py check .
