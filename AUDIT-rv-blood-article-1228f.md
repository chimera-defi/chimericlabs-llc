# Audit: drop launch date + Wren-kit guard (fa5274b0..d138f7d3)

VERDICT: MERGE OK
- Launch date gone from article header (research/bloodling/index.html:108), its JSON-LD datePublished (research/bloodling/index.html:89, template research/bloodling/copy/page.html:78), the research.html Bloodling card (research.html:133) and the #d JSON (research/bloodling/index.html:336); no "30 Dec 2026"/2026-12-30 left repo-wide; only date-free rl_started "28 December" remains, which is the training start, not the launch.
- make.py without kit exits 1 with the clear message (tested, exit=1, no side effects; empty WREN_KIT falls back to the default and fails the same way). WREN_KIT honored: dummy kit at /tmp/fakekit/wren.py was invoked as `wren.py build <copy>` before failing later at the missing dist (expected for a stub). README matches: kit = wren.py, not in repo (find confirms), default under ~/.claude/skills/wren/, built page committed.
- No private paths/keys/personal data added; only generic ~/.claude/skills default that pre-existed.
- HTML/JSON intact: built ld+json and #d JSON parse; template id="d" placeholder JSON was already invalid pre-diff (placeholders), built page is what ships. Header/card markup valid after <time> removal.
- Nothing else changed meaning: remaining hunks are the same date removal propagated to data.json/make_data.py/#d JSON; article words untouched.
Not run: full Pages deploy (share.py check) and a real wren.py rebuild (kit absent by design).
