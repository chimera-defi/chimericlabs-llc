"""The scrolling TOC focus rule must reach non-.ds-page pages such as research/bloodling. Run: python3 -m unittest tests/test_disclose_css.py"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSS = (ROOT / "assets/disclose.css").read_text(encoding="utf-8")
BLOODLING = (ROOT / "research/bloodling/index.html").read_text(encoding="utf-8")


class DiscloseCss(unittest.TestCase):
    def test_scrolling_toc_focus_rule_reaches_non_ds_page(self):
        self.assertIn('<link rel="stylesheet" href="../../assets/disclose.css">', BLOODLING)
        self.assertIn("<body>", BLOODLING)
        self.assertIn('<nav class="toc" id="contents"', BLOODLING)
        self.assertRegex(BLOODLING, r"\.layout \.toc\s*\{[^}]*overflow-y:\s*auto")
        self.assertNotIn("--color-accent:", BLOODLING)
        rule = re.search(r"([^{}]+)\{([^{}]*outline-offset:\s*-2px;[^{}]*)\}", CSS)
        self.assertIsNotNone(rule)
        selector, body = rule.group(1).strip(), rule.group(2)
        self.assertIn("a:focus-visible", selector)
        self.assertNotIn(".ds-page", selector)
        self.assertRegex(selector, r"\.toc\b")
        self.assertRegex(body, r"outline:\s*2px solid var\(--color-accent,\s*var\(--accent-ink\)\)")


if __name__ == "__main__":
    unittest.main()
