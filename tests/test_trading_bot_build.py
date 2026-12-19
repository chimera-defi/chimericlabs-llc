#!/usr/bin/env python3
"""Regression test for the trading-bot page build. Run: python3 -m unittest tests/test_trading_bot_build.py"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "research" / "trading-bot-contract"


class NeedExpression(unittest.TestCase):
    def test_keywords_and_quoted_text_are_not_read_as_data_paths(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            page = root / "research" / "trading-bot-contract"
            page.mkdir(parents=True)
            (root / "scripts").symlink_to(REPO / "scripts", target_is_directory=True)
            for name in ("build.py", "data.json", "page.src.html"):
                (page / name).write_bytes((CONTRACT / name).read_bytes())
            with (page / "page.src.html").open("a") as fh:
                # `in` was substituted as a data path, and so was a word inside a string.
                fh.write('\n<!--need: sets.all.days in [30]-->\n<!--need: meta.last != "five minutes"-->\n')
            p = subprocess.run([sys.executable, "-I", str(page / "build.py")], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue((page / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()
