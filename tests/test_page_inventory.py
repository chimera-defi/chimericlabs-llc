#!/usr/bin/env python3
"""The page inventory gate: a heading or block that leaves a research page is a finding unless moved.

Runs scripts/check_page_inventory.py against throwaway git repos so the test does
not depend on the real history. Run: python3 -m pytest tests/test_page_inventory.py
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_page_inventory.py"

BASE = '<html><body><h2 id="a">Commits by project since October 2025, merged or not</h2>' \
       '<figure class="donut-wrap"><svg role="img"></svg></figure>' \
       '<h2 id="b">Method</h2></body></html>'


def run(repo, base, head):
    return subprocess.run(
        [sys.executable, str(SCRIPT), base, head, "--repo", repo],
        capture_output=True, text=True,
    )


class LiveLosses(unittest.TestCase):
    PAGE = ('<h2>Speed against the median</h2><svg><rect/><rect/><rect/><rect/></svg><svg></svg>'
            '<div class="speed-bar"></div><img src="a.png">')

    def test_a_chart_an_emptied_svg_and_a_missing_page_are_losses(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from check_page_inventory import losses, measure
        old = measure(self.PAGE)
        self.assertEqual(losses(old, measure(self.PAGE)), [])
        self.assertEqual(losses(old, measure(self.PAGE.replace("<svg></svg>", ""))), ["svg 2 -> 1"])
        self.assertEqual(losses(old, measure(self.PAGE.replace("<rect/>", ""))), ["marks 4 -> 0"])
        self.assertEqual(losses(old, measure(self.PAGE.replace('class="speed-bar"', ""))), ["bars 1 -> 0"])
        self.assertEqual(losses(old, None), ["page gone"])


class PageInventory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True).stdout

    def commit(self, html, message="edit"):
        page = Path(self.repo) / "research" / "x" / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(html)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def test_a_revision_that_does_not_resolve_fails_the_gate(self):
        base = self.commit(BASE)
        for pair in ((base, "nope"), ("", base)):
            with self.subTest(pair=pair):
                out = run(self.repo, *pair)
                self.assertEqual(out.returncode, 1)
                self.assertIn("not a commit", out.stderr)

    def test_a_heading_that_leaves_the_page_is_a_finding(self):
        base = self.commit(BASE)
        head = self.commit("<html><body><h2>Method</h2></body></html>")
        out = run(self.repo, base, head)
        self.assertIn("commits by project since october # merged or not", out.stdout)
        self.assertIn("LOST BLOCK", out.stdout)
        self.assertEqual(out.returncode, 1)

    def test_a_reworded_or_renumbered_heading_is_not_a_finding(self):
        base = self.commit(BASE)
        head = self.commit('<html><body><h2>Commits by project since October 2026</h2>'
                           '<figure class="donut-wrap"><svg role="img"></svg></figure>'
                           '<h2>Method</h2></body></html>')
        out = run(self.repo, base, head)
        self.assertEqual(out.stdout.strip(), "0 finding(s) across 1 changed page(s)")
        self.assertEqual(out.returncode, 0)

    def test_a_removes_line_waives_the_finding(self):
        base = self.commit(BASE)
        head = self.commit("<html><body><h2>Method</h2></body></html>", "drop the donut\n\nremoves: commits by project")
        out = run(self.repo, base, head)
        self.assertNotIn("commits by project", out.stdout)
        self.assertIn("LOST BLOCK", out.stdout)  # a heading waiver does not cover the chart
        head = self.commit("<html><body><h2>Method</h2> </body></html>", "again\n\nremoves: figure\nremoves: svg")
        out = run(self.repo, base, head)
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_a_removes_line_on_an_earlier_commit_of_the_range_counts(self):
        base = self.commit(BASE)
        self.commit("<html><body><h2>Method</h2></body></html>", "drop\n\nremoves: commits by project\nremoves: figure\nremoves: svg")
        self.git("commit", "-q", "--allow-empty", "-m", "Merge the branch")
        out = run(self.repo, base, self.git("rev-parse", "HEAD").strip())
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_a_heading_moved_behind_a_named_link_is_not_a_finding(self):
        base = self.commit(BASE)
        head = self.commit('<html><body><a href="data.html">Commits by project since October 2025, merged or not</a>'
                           '<figure class="donut-wrap"><svg role="img"></svg></figure><h2>Method</h2></body></html>')
        out = run(self.repo, base, head)
        self.assertNotIn("commits by project", out.stdout)
        self.assertEqual(out.returncode, 0)


if __name__ == "__main__":
    unittest.main()
