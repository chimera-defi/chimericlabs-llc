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

if __name__ == "__main__":
    unittest.main()
