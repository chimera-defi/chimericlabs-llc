"""Regression tests for audit fixes. Run: python3 -m unittest tests/test_audit_fixes.py"""
import pathlib
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

import share  # noqa: E402


class ShareParsing(unittest.TestCase):
    def test_old_meta_tags_are_removed_with_any_attribute_order_or_quotes(self):
        src = ('<html><head><title>T</title>\n'
               '<meta content="Old title" property="og:title">\n'
               "<meta name='twitter:card' content='stale-card'>\n"
               '<meta name="description" content="Keep">\n</head><body></body></html>')
        out = share.put_block(src, "<!-- share:meta -->\nNEW\n<!-- /share:meta -->\n")
        self.assertNotIn("Old title", out)
        self.assertNotIn("stale-card", out)
        self.assertIn('content="Keep"', out)
        self.assertTrue(out.count("<!-- share:meta -->") == 1)

    def test_video_title_with_angle_bracket_in_aria_label(self):
        src = ('<html><body><main><h2 id="film">Heading</h2>'
               '<video aria-label="A > B" poster="posters/a.png"><source src="films/a.mp4" type="video/mp4"></video>'
               '</main></body></html>')
        try:
            (v,) = share.videos(src)
        except SystemExit as error:
            self.fail(f"videos() rejected a valid aria-label with '>': {error}")
        self.assertEqual(v["title"], "A > B")
        self.assertEqual(v["poster"], "posters/a.png")
        self.assertEqual(v["mp4"], "films/a.mp4")


class MirrorParsing(unittest.TestCase):
    def test_unquoted_root_relative_urls_are_rewritten_to_source_origin(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed("<main><a href=/blog/ethereum-client-bakeoff?x=1>a</a>"
                        "<img src=/img/a.png alt=1></main>")
            parser.close()
            out = "".join(parser.output)
        self.assertIn('href="../ethereum-client-bakeoff/?x=1"', out)
        self.assertIn('src="https://example.test/img/a.png"', out)


if __name__ == "__main__":
    unittest.main()
