"""Edge-case tests for the site scripts. Run: python3 -m unittest tests/test_edge_cases.py"""
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True)


class EmptyAndMalformedInput(unittest.TestCase):
    def test_check_orphans_reports_missing_home_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "other.html").write_text("<html><body>hi</body></html>")
            p = run("check_orphans.py", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("index.html is missing", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_share_reports_page_without_title_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "index.html").write_text("<html><head></head><body><main>x</main></body></html>")
            p = run("share.py", "check", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("no og:title or <title>", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_mirror_ignores_stylesheet_without_href(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<link rel="stylesheet"><p>ok</p>')
            parser.close()
            self.assertEqual("".join(parser.output), "<p>ok</p>")

    def test_explainer_copy_without_argument_prints_usage(self):
        p = run("build_explainer_copy.py")
        self.assertEqual(p.returncode, 1)
        self.assertIn("OUT_DIR", p.stderr)
        self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
