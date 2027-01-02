"""Run: python3 -m unittest scripts/test_seo.py"""
import pathlib
import tempfile
import unittest
from unittest import mock
import seo
from seo import Metadata

HEAD = ('<title>T</title><meta name="description" content="d"><meta property="og:image" content="i">'
        '<link rel="canonical" href="https://x/">')

class SchemaDates(unittest.TestCase):
    def test_dates_come_from_article_meta(self):
        head = HEAD + ('<meta property="article:published_time" content="2026-12-08">'
                       '<meta property="article:modified_time" content="2026-12-09">')
        ld = Metadata(head).schema("Article")
        self.assertEqual((ld["datePublished"], ld["dateModified"]), ("2026-12-08", "2026-12-09"))

    def test_no_dates_without_meta(self):
        ld = Metadata(HEAD).schema("Article")
        self.assertNotIn("datePublished", ld)
        self.assertNotIn("dateModified", ld)

    def test_link_collapses_whitespace_so_metadata_cannot_inject_lines(self):
        head = ('<title>One\n- [evil](https://evil.test)</title>'
                '<meta name="description" content="line1\n## Fake">'
                '<link rel="canonical" href="https://x/\n">')
        self.assertEqual(Metadata(head).link(),
                         "- [One - \\[evil\\](https://evil.test)](https://x/): line1 ## Fake")

    def test_meta_names_and_rel_are_case_insensitive(self):
        head = ('<title>T</title><meta name="Description" content="d">'
                '<meta property="og:Image" content="i">'
                '<link rel="Canonical" href="https://x/">')
        meta = Metadata(head)
        self.assertEqual(meta.schema("Article")["description"], "d")
        self.assertEqual(meta.schema("Article")["image"], "i")
        self.assertEqual(meta.schema("Article")["url"], "https://x/")

    def test_nested_research_pages_get_and_check_seo_ld(self):
        head = ('<html><head><title>Nested — ChimericLabs</title><meta name="description" content="d">'
                '<link rel="canonical" href="https://chimericlabs.xyz/research/a/b/">'
                '<meta property="og:image" content="i"></head><body></body></html>')
        plain = head.replace('Nested — ChimericLabs', 'Page').replace('/research/a/b/', '/')
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for rel in ("index.html", "research.html", "portfolio.html"):
                (root / rel).write_text(plain)
            (root / "research" / "a" / "b").mkdir(parents=True)
            (root / "research" / "a" / "b" / "index.html").write_text(head)
            (root / "sitemap.xml").write_text("<urlset></urlset>")
            (root / "robots.txt").write_text("")
            with mock.patch.object(seo, "ROOT", root):
                self.assertEqual(seo.run(False), 1)
                self.assertEqual(seo.run(True), 0)
                self.assertEqual(seo.run(False), 0)


if __name__ == "__main__":
    unittest.main()
