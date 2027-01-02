"""Run: python3 -m unittest scripts/test_seo.py"""
import unittest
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

if __name__ == "__main__":
    unittest.main()
