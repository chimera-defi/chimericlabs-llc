#!/usr/bin/env python3
"""The deploy-built llms-full.txt lists every research page's title, URL and readable body."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BuildLlmsFull(unittest.TestCase):
    def test_research_pages_become_title_url_and_plain_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "research" / "demo").mkdir(parents=True)
            (root / "games" / "play" / "x").mkdir(parents=True)
            (root / "research" / "demo" / "index.html").write_text(
                "<html><head><title>Demo — ChimericLabs</title>"
                '<meta name="description" content="d"></head><body>'
                "<nav><a href='/'>Home</a></nav>"
                '<!-- share:bar --><div class="share">Share on X</div><!-- /share:bar -->'
                "<script>var x=1;</script><footer>ChimericLabs LLC</footer>"
                "<h1>Demo</h1><p><b>Step 1 of 8</b>What was claimed</p><table><tr><th>A</th><th>B</th></tr>"
                "<tr><td>1</td><td>2</td></tr></table><pre><code>{\n  \"a\": 1\n}</code></pre></body></html>",
                encoding="utf-8")
            (root / "research" / "moved").mkdir()
            (root / "research" / "moved" / "index.html").write_text(
                '<html><head><title>Moved: Demo</title><meta name="robots" content="noindex">'
                '<meta http-equiv="refresh" content="0; url=/research/demo/"></head><body>Moved</body></html>',
                encoding="utf-8")
            (root / "games" / "play" / "x" / "index.html").write_text(
                "<html><head><title>Play</title></head><body>play</body></html>", encoding="utf-8")
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_llms_full.py"), str(root),
                                "--base", "https://example.test/"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            out = (root / "llms-full.txt").read_text(encoding="utf-8")
            self.assertIn("## Demo", out)
            self.assertIn("https://example.test/research/demo/", out)
            self.assertIn("Step 1 of 8 What was claimed", out)
            self.assertIn("A | B", out)
            self.assertIn("1 | 2", out)
            self.assertIn('{\n  "a": 1\n}', out)
            self.assertNotIn("Share on X", out)
            self.assertNotIn("ChimericLabs LLC", out)
            self.assertNotIn("var x=1", out)
            self.assertNotIn("Home", out)
            self.assertNotIn("Moved: Demo", out)
            self.assertNotIn("play", out)

    def test_refuses_symlinked_output_outside_site(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "site"
            (root / "research" / "demo").mkdir(parents=True)
            (root / "research" / "demo" / "index.html").write_text(
                "<html><head><title>Demo</title><meta name=\"description\" content=\"d\"></head><body>hi</body></html>",
                encoding="utf-8")
            outside = Path(tmp) / "outside.txt"
            outside.write_text("untouched\n", encoding="utf-8")
            (root / "llms-full.txt").symlink_to(outside)
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_llms_full.py"), str(root),
                                "--base", "https://example.test/"], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(outside.read_text(encoding="utf-8"), "untouched\n")


if __name__ == "__main__":
    unittest.main()
