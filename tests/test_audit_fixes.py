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

    def test_only_real_url_attributes_are_rewritten(self):
        from mirror_eth2_articles import ArticleMirror
        origin = "https://example.test"
        cases = {
            '<img alt="see src=/demo clip">': '<img alt="see src=/demo clip">',
            '''<a title="href='/x'">''': '''<a title="href='/x'">''',
            '<img alt="line one\nsrc=/demo">': '<img alt="line one\nsrc=/demo">',
            '<img alt=a?src=/demo>': '<img alt=a?src=/demo>',
            '<img data-src="/lazy.png">': '<img data-src="/lazy.png">',
            # Text that ends in href= must not hide the real attribute after it.
            '<img title="use href=" src="/a.png">': f'<img title="use href=" src="{origin}/a.png">',
            '<img alt src="/a.png">': f'<img alt src="{origin}/a.png">',
            "<use xlink:href='/i.svg#x'/>": f"<use xlink:href='{origin}/i.svg#x'/>",
        }
        for tag, want in cases.items():
            with self.subTest(tag=tag), tempfile.TemporaryDirectory() as d:
                parser = ArticleMirror(origin, origin, "x", pathlib.Path(d) / "assets")
                parser.feed(tag)
                parser.close()
                self.assertEqual("".join(parser.output), want)


class AtomicWriteModes(unittest.TestCase):
    def test_safe_write_replaces_symlink_without_copying_target_mode(self):
        from safe_write import write_text
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            victim = root / "victim.txt"
            victim.write_text("ORIGINAL")
            victim.chmod(0o600)
            target = root / "out.txt"
            target.symlink_to(victim)
            write_text(target, "NEW")
            self.assertEqual(victim.read_text(), "ORIGINAL")
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)
            self.assertEqual(target.read_text(), "NEW")

    def test_share_atomic_save_replaces_symlink_without_copying_target_mode(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            victim = root / "victim.txt"
            victim.write_text("ORIGINAL")
            victim.chmod(0o600)
            target = root / "out.html"
            target.symlink_to(victim)
            share.atomic_save(target, lambda tmp: tmp.write_text("NEW"))
            self.assertEqual(victim.read_text(), "ORIGINAL")
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)
            self.assertEqual(target.read_text(), "NEW")


if __name__ == "__main__":
    unittest.main()
