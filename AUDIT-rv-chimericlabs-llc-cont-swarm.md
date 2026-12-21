# Audit: commits bd8bd9f68f..HEAD (rv-audit-chimericlabs-llc-cont)

Verdict: land, with one fix (db1521c): the unquoted href/src branch added by
b47cc5a matched inside another attribute's quoted value and rewrote it, e.g.
`<img alt="see src=/demo clip">` came out as
`alt="see src="https://example.test/demo" clip"` - broken markup on a
well-formed page. Fixed by skipping any URL_ATTRIBUTE match that begins inside
a quoted attribute value; the same filter also stops the pre-existing
quoted-branch variant (`title="href='/x'"`), which base corrupted identically.
Unquoted root-relative rewrites still fire (tests/test_audit_fixes.py
MirrorParsing passes unchanged) and the mirror of eth2quickstart.com is
byte-identical to base.

The other two commits check out: 23d6c6f's TAG_BODY parsing only widens what
was truncated at `>` inside quotes (fuzzed base vs HEAD over repo pages and
synthetic pages: no case where base succeeded and HEAD lost title/mp4/poster),
and put_block's META removal removes exactly the og:/twitter: set OLD_META did,
in any order/quote style, keeping `<meta name="description">`,
`article:published_time`, `robots`. 2f8d048's symlink mode guard reproduces the
intent (regular files keep their mode, symlinked dst gets 0644, target outside
untouched) and tests/test_security.py symlink tests pass.

Residual, left alone: a page tag with an unbalanced quote makes the new
TAG_BODY regexes pair the quote far away and silently drop that video from
videos() (base mis-truncated but still found it). Every h/summary/video/source
tag in the repo is quote-balanced today, so nothing in-tree regresses.

Commands ran:
- uv run --no-project python3 -m unittest tests.test_audit_fixes -v
- uv run --with Pillow --no-project python3 -m unittest discover -s tests -p "test_*.py"   (106 tests, OK; base bd8bd9f68f: 101 tests, OK, same 4 PIL errors without --with Pillow)
- uv run --with Pillow --no-project python3 scripts/test_share.py   (19, OK)
- uv run --no-project python3 scripts/share.py check .   (share tags ok on 129 pages)
- uv run --no-project python3 scripts/mirror_eth2_articles.py --out /tmp/mirFIX vs base /tmp/mirBASE: diff -r identical
