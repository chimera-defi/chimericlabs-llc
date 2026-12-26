#!/usr/bin/env python3
"""Run: python3 -m unittest tests/test_code_font.py"""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import share  # noqa: E402


class CodeFontSurvivesDeploy(unittest.TestCase):
    def test_link_is_outside_the_share_block_that_apply_replaces(self):
        pages = [p for p in (REPO / "research").glob("*/index.html") if 'class="code-hl' in p.read_text()]
        self.assertTrue(pages)
        for p in pages:
            with self.subTest(page=p.parent.name):
                self.assertIn("assets/code-font.css", share.BLOCK.sub("", p.read_text()))


if __name__ == "__main__":
    unittest.main()
