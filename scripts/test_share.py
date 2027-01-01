#!/usr/bin/env python3
"""Tests for scripts/share.py. Run: python3 -I scripts/test_share.py"""
import contextlib
import io
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import share  # noqa: E402

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<meta name="description" content="{desc}"></head>
<body><main>
<h2 id="film">A film</h2>
{body}
</main><footer>f</footer></body></html>"""

VIDEO = ('<video controls poster="posters/a.png" aria-label="Clip one" width="1280" height="720" lang="en">'
         '<source src="films/a.mp4" type="video/mp4">'
         '<track kind="captions" src="captions/en.vtt" srclang="en" label="English" default>'
         '</video>')


def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def card(root, rel="assets/cards/home.jpg", size=(1200, 600)):
    from PIL import Image
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "#0A1311").save(p, quality=88)
    return p


class Info(unittest.TestCase):
    def test_prefers_og_meta_and_article_type(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            p = write(root, "research/x/index.html",
                      '<html><head><title>T</title>'
                      '<meta property="og:title" content="OG T">'
                      '<meta property="og:description" content="OG D">'
                      '<meta name="description" content="plain D"></head><body></body></html>')
            info = share.page_info(root, p)
            self.assertEqual(info["title"], "OG T")
            self.assertEqual(info["desc"], "OG D")
            self.assertEqual(info["type"], "article")

    def test_falls_back_to_title_tag_and_first_paragraph(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            p = write(root, "index.html",
                      '<html><head><title>Plain &amp; Title</title></head>'
                      '<body><main><p>First <b>para</b>   here.</p><p>Second.</p></main></body></html>')
            info = share.page_info(root, p)
            self.assertEqual(info["title"], "Plain & Title")
            self.assertEqual(info["desc"], "First para here.")
            self.assertEqual(info["type"], "website")


class Videos(unittest.TestCase):
    def src(self, body, title="T"):
        return PAGE.format(title=title, desc="d", body=body)

    def test_parses_fields_caption_anchor_and_track(self):
        src = self.src('<figure>' + VIDEO +
                       '<p class="figcap">The caption.</p></figure>')
        (v,) = share.videos(src)
        self.assertEqual(v["mp4"], "films/a.mp4")
        self.assertEqual(v["poster"], "posters/a.png")
        self.assertEqual(v["title"], "Clip one")
        self.assertEqual(v["caption"], "The caption.")
        self.assertEqual(v["anchor"], "film")
        self.assertEqual(v["w"], "1280")
        self.assertEqual(v["h"], "720")
        self.assertEqual(v["lang"], "en")
        self.assertIn("default", v["tracks"][0])

    def test_heading_titles_video_inside_details(self):
        src = self.src('<details id="d1"><summary>Our film</summary>' + VIDEO + "</details>")
        (v,) = share.videos(src)
        # aria-label wins for the title, but the details anchor is still found
        self.assertEqual(v["title"], "Clip one")
        self.assertEqual(v["anchor"], "d1")
        src2 = self.src('<details id="d1"><summary>Our film</summary>' +
                        VIDEO.replace(' aria-label="Clip one"', "") + "</details>")
        (v2,) = share.videos(src2)
        self.assertEqual(v2["title"], "Our film")
        self.assertEqual(v2["anchor"], "d1")

    def test_caption_after_wins_over_before(self):
        src = self.src('<p class="figcap">Before.</p>' + VIDEO +
                       '<p class="figcap">After.</p><h3>Next</h3>')
        (v,) = share.videos(src)
        self.assertEqual(v["caption"], "After.")
        src2 = self.src('<p class="figcap">Before.</p>' + VIDEO + "<h3>Next</h3>")
        (v2,) = share.videos(src2)
        self.assertEqual(v2["caption"], "Before.")

    def test_caption_does_not_cross_a_cell_boundary(self):
        src = self.src(VIDEO + '<h3>Next</h3><p class="figcap">Far.</p>')
        (v,) = share.videos(src)
        self.assertIsNone(v["caption"])
        src2 = self.src('<p class="figcap">Prev.</p><h3>Other</h3>' + VIDEO)
        (v2,) = share.videos(src2)
        self.assertIsNone(v2["caption"])
        src3 = self.src('<div class="vcell">' + VIDEO +
                        '</div><div class="vcell"><p class="figcap">Next cell.</p></div>')
        (v3,) = share.videos(src3)
        self.assertIsNone(v3["caption"])

    def test_caption_does_not_cross_a_figure(self):
        src = self.src('<figure><p class="figcap">First.</p>' + VIDEO + '</figure>'
                       '<figure><p class="figcap">Second.</p>' +
                       VIDEO.replace("a.mp4", "b.mp4").replace("a.png", "b.png") + '</figure>')
        v1, v2 = share.videos(src)
        self.assertEqual(v1["caption"], "First.")
        self.assertEqual(v2["caption"], "Second.")

    def test_caption_does_not_cross_details_boundary(self):
        src = self.src('<p class="figcap">Outside.</p><details id="d1">' + VIDEO + "</details>")
        (v,) = share.videos(src)
        self.assertIsNone(v["caption"])
        src2 = self.src('<details id="d1"><summary>S</summary>' + VIDEO +
                        '</details><p class="figcap">Outside.</p>')
        (v2,) = share.videos(src2)
        self.assertIsNone(v2["caption"])

    def test_duplicate_titles_get_caption_suffix(self):
        v2 = VIDEO.replace("a.mp4", "b.mp4").replace("a.png", "b.png")
        src = self.src('<figure>' + VIDEO + '<p class="figcap">One.</p></figure>' +
                       '<figure>' + v2 + '<p class="figcap">Two.</p></figure>')
        vs = share.videos(src)
        self.assertEqual(len(vs), 2)
        self.assertEqual(vs[0]["title"], "Clip one: One.")
        self.assertEqual(vs[1]["title"], "Clip one: Two.")

    def test_autoplay_video_is_skipped(self):
        loop = VIDEO.replace("<video ", '<video autoplay ')
        src = self.src(VIDEO + loop)
        (v,) = share.videos(src)
        self.assertEqual(v["mp4"], "films/a.mp4")

    def test_missing_mp4_or_poster_exits(self):
        with self.assertRaises(SystemExit):
            share.videos(self.src(VIDEO.replace('poster="posters/a.png"', "")))
        with self.assertRaises(SystemExit):
            share.videos(self.src(VIDEO.replace('<source src="films/a.mp4" type="video/mp4">', "")))

    def test_untitled_video_exits(self):
        src = self.src(VIDEO.replace(' aria-label="Clip one"', ""))
        src = src.replace('<h2 id="film">A film</h2>', "")  # no heading or summary to title it
        with self.assertRaises(SystemExit):
            share.videos(src)


class Rewrite(unittest.TestCase):
    def test_put_block_strips_old_meta_and_share_block_once(self):
        src = ('<html><head><title>T</title>\n<!-- share:meta -->\nold\n<!-- /share:meta -->\n'
               '<meta property="og:title" content="stale">\n'
               '<meta name="twitter:card" content="summary">\n</head><body></body></html>')
        once = share.put_block(src, "<!-- share:meta -->\n<meta property=\"og:title\" content=\"New\">\n<!-- /share:meta -->\n")
        twice = share.put_block(once, "<!-- share:meta -->\n<meta property=\"og:title\" content=\"New\">\n<!-- /share:meta -->\n")
        self.assertEqual(once, twice)
        self.assertEqual(once.count("og:title"), 1)
        self.assertNotIn("old", once)
        self.assertNotIn("stale", once)
        self.assertNotIn('content="summary"', once)

    def test_put_bars_inserts_before_main_and_is_idempotent(self):
        src = "<html><body><main>x</main><footer>f</footer></body></html>"
        bar = share.bar("https://x/", "T", "Share this page")
        once = share.put_bars(src, bar, [])
        self.assertIn("<!-- share:bar -->", once)
        self.assertLess(once.index("share:bar"), once.index("</main>"))
        twice = share.put_bars(once, bar, [])
        self.assertEqual(once.count("<!-- share:bar -->"), 1)
        self.assertEqual(twice, once)

    def test_put_bars_video_bars_land_at_video_end(self):
        src = "<html><body><main><p>top</p><video></video><p>bottom</p></main></body></html>"
        end = src.index("</video>") + len("</video>")
        vbar = share.bar("https://x/v", "V", "Share V", "v.html")
        out = share.put_bars(src, share.bar("https://x/", "T", "l"), [(end, vbar)])
        self.assertLess(out.index("</video>"), out.index("share:bar video"))
        self.assertLess(out.index("share:bar video"), out.index("<p>bottom"))

    def test_bundled_template_gets_no_bar(self):
        src = '<html><body><script type="__bundler/template">x</script></body></html>'
        self.assertEqual(share.put_bars(src, "B", []), src)

    def test_no_anchor_exits(self):
        with self.assertRaises(SystemExit):
            share.put_bars("bare text, no body tags", "B", [])


class Paths(unittest.TestCase):
    def test_url_card_watch_stem_prefix_tweet_shorten(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            p = write(root, "research/foo/index.html", "x")
            self.assertEqual(share.url_of(root, p), "https://chimericlabs.xyz/research/foo/")
            self.assertEqual(share.card_rel(root, p), "assets/cards/research-foo.jpg")
            w = write(root, "watch/research-foo/a-film/index.html", "x")
            self.assertEqual(share.card_rel(root, w), "watch/research-foo/a-film/card.jpg")
            v = {"mp4": "films/a%20b.mp4", "end": 0}
            self.assertEqual(share.stem(v), "a%20b")
            self.assertEqual(share.watch_dir(root, p, v),
                             root / "watch" / "research-foo" / "a%20b")
            self.assertEqual(share.rel_prefix(root, p), "../../")
            self.assertEqual(share.rel_prefix(root, write(root, "index.html", "x")), "")
        self.assertIn("url=https%3A%2F%2F", share.tweet_url("https://chimericlabs.xyz/?a=b", "T"))
        self.assertEqual(share.shorten("short", 70), "short")
        long = "word " * 40
        self.assertLessEqual(len(share.shorten(long.strip(), 70)), 70)
        self.assertTrue(share.shorten(long.strip(), 70).endswith("…"))


class Cards(unittest.TestCase):
    def test_bundled_page_video_gets_no_watch_card(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            from PIL import Image
            (root / "posters").mkdir()
            Image.new("RGB", (320, 180), "#000").save(root / "posters" / "a.png")
            card(root)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.",
                  body=VIDEO + '<script type="__bundler/template">x</script>'))
            share.cards(root)
            self.assertFalse((root / "watch" / "a" / "card.jpg").exists())

    @unittest.skipUnless(shutil.which("google-chrome"), "needs google-chrome to draw a title card")
    def test_root_relative_video_poster_resolves_from_site_root(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            from PIL import Image
            (root / "assets").mkdir()
            Image.new("RGB", (320, 180), "#000").save(root / "assets" / "p.jpg")
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.",
                  body='<h2 id="film">A film</h2>'
                       '<video controls poster="/assets/p.jpg" aria-label="Clip">'
                       '<source src="/films/a.mp4" type="video/mp4"></video>'))
            with mock.patch.object(share, "text_card"):
                share.cards(root)
            self.assertTrue((root / "watch" / "a" / "card.jpg").exists())

    def test_root_relative_poster_is_used_for_page_card(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            from PIL import Image
            (root / "assets").mkdir()
            Image.new("RGB", (320, 180), "#000").save(root / "assets" / "p.jpg")
            write(root, "index.html",
                  '<html><head><title>Home</title>'
                  '<meta property="og:image" content="https://chimericlabs.xyz/assets/p.jpg"></head>'
                  '<body><main><h2 id="film">A film</h2>'
                  '<video controls poster="/assets/p.jpg" aria-label="Clip">'
                  '<source src="/films/a.mp4" type="video/mp4"></video></main></body></html>')
            with mock.patch.object(share, "text_card", side_effect=AssertionError("should crop poster")):
                share.cards(root)
            self.assertTrue((root / "assets" / "cards" / "home.jpg").exists())


class EndToEnd(unittest.TestCase):
    def test_absolute_site_video_urls_apply(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            from PIL import Image
            (root / "posters").mkdir()
            (root / "films").mkdir()
            Image.new("RGB", (320, 180), "#000").save(root / "posters" / "a.png")
            (root / "films" / "a.mp4").write_bytes(b"x")
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.",
                  body='<h2 id="film">A film</h2><video controls poster="https://chimericlabs.xyz/posters/a.png" aria-label="Clip one" width="1280" height="720"><source src="https://chimericlabs.xyz/films/a.mp4" type="video/mp4"></video>'))
            card(root)
            info = share.page_info(root, root / "index.html")
            (v,) = share.videos(info["src"])
            card(root, str(share.watch_dir(root, root / "index.html", v).relative_to(root)) + "/card.jpg")
            share.apply(root)
            doc = (share.watch_dir(root, root / "index.html", v) / "index.html").read_text()
            self.assertIn('src="../../films/a.mp4"', doc)
            self.assertIn('poster="../../posters/a.png"', doc)

    def test_bundled_page_with_video_gets_no_video_page_and_passes_check(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.",
                  body="<p>intro</p>" + VIDEO + '<script type="__bundler/template">x</script>'))
            card(root)
            card(root, "watch/a/card.jpg")
            share.apply(root)
            self.assertFalse((root / "watch" / "a" / "index.html").exists())
            self.assertEqual(share.check(root), 0)

    def test_apply_failure_writes_no_video_pages(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.", body=VIDEO))
            write(root, "research/b/index.html", PAGE.format(title="B", desc="B page.", body=VIDEO.replace("a.mp4", "b.mp4")))
            card(root)
            card(root, "assets/cards/research-b.jpg")
            card(root, "watch/a/card.jpg")
            before = (root / "index.html").read_text()
            with self.assertRaises(SystemExit):
                share.apply(root)
            self.assertFalse((root / "watch" / "a" / "index.html").exists())
            self.assertEqual((root / "index.html").read_text(), before)

    def test_apply_then_check_on_tmp_site(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.",
                  body="<p>intro</p>" + VIDEO + '<p class="figcap">A clip.</p>'))
            card(root)
            # apply needs the watch page's card before it writes tags
            info = share.page_info(root, root / "index.html")
            (v,) = share.videos(info["src"])
            d = share.watch_dir(root, root / "index.html", v)
            card(root, str(d.relative_to(root)) + "/card.jpg")

            share.apply(root)
            watch = d / "index.html"
            self.assertTrue(watch.exists())
            page = (root / "index.html").read_text()
            self.assertIn("<!-- share:bar video -->", page)
            self.assertIn('property="og:title" content="Home"', page)
            doc = watch.read_text()
            self.assertIn("<title>Clip one — Home</title>", doc)
            self.assertIn('src="../../films/a.mp4"', doc)
            self.assertNotIn(" default", doc.split("<track", 1)[1].split(">", 1)[0])

            share.apply(root)  # second run must not duplicate bars or meta
            self.assertEqual(page, (root / "index.html").read_text())
            self.assertEqual(doc, watch.read_text())

            self.assertEqual(share.check(root), 0)

    def test_watch_page_keeps_a_data_uri_favicon(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            icon = ('<link rel="icon" href="data:image/svg+xml,<svg xmlns=\'http://www.w3.org/2000/svg\' '
                    'viewBox=\'0 0 32 32\'><rect width=\'32\' height=\'32\' fill=\'%2300c4ff\'/></svg>" />')
            page = PAGE.format(title="Home", desc="Home page.", body="<p>intro</p>" + VIDEO)
            write(root, "index.html", page.replace("</head>", icon + "</head>"))
            card(root)
            info = share.page_info(root, root / "index.html")
            (v,) = share.videos(info["src"])
            d = share.watch_dir(root, root / "index.html", v)
            card(root, str(d.relative_to(root)) + "/card.jpg")

            share.apply(root)
            doc = (d / "index.html").read_text()
            self.assertIn("00c4ff", doc)  # the > inside the SVG data URI does not end the tag
            self.assertIn("</svg>", doc)

    def test_watch_page_refuses_a_video_asset_that_leaves_the_site(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            esc = ('<video controls poster="posters/a.png" aria-label="Clip one">'
                   '<source src="../../../outside/v.mp4" type="video/mp4"></video>')
            p = write(root, "research/deep/index.html", PAGE.format(title="Deep", desc="d", body=esc))
            info = share.page_info(root, p)
            (v,) = share.videos(info["src"])
            with self.assertRaises(SystemExit) as cm:
                share.watch_page(root, p, info, v)
            self.assertIn("leaves the site", str(cm.exception))
            esc_track = VIDEO.replace('src="captions/en.vtt"', 'src="../../../outside/en.vtt"')
            p2 = write(root, "research/deep/b.html", PAGE.format(title="B", desc="d", body=esc_track))
            info2 = share.page_info(root, p2)
            (v2,) = share.videos(info2["src"])
            with self.assertRaises(SystemExit) as cm2:
                share.watch_page(root, p2, info2, v2)
            self.assertIn("leaves the site", str(cm2.exception))


class Check(unittest.TestCase):
    def applied(self, root):
        write(root, "index.html", PAGE.format(title="Home", desc="Home page.", body="<p>intro</p>"))
        card(root)
        share.apply(root)
        return root / "index.html"

    def run_check(self, root):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = share.check(root)
        return code, out.getvalue()

    def test_check_reports_missing_meta_and_bar(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.", body="<p>x</p>"))
            card(root)
            code, out = self.run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("og:title is None", out)
            self.assertIn("no share bar", out)

    def test_check_reports_missing_bar(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            page = self.applied(root)
            page.write_text(page.read_text().replace("<!-- share:bar -->", "<!-- gone -->"))
            code, out = self.run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("no share bar", out)

    def test_check_reports_missing_card(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            self.applied(root)
            (root / "assets/cards/home.jpg").unlink()
            code, out = self.run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("card image assets/cards/home.jpg is missing", out)

    def test_check_reports_page_sharing_another_pages_card(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "a.html", PAGE.format(title="A", desc="A page.", body="<p>x</p>"))
            write(root, "a/index.html", PAGE.format(title="A index", desc="A index page.", body="<p>y</p>"))
            card(root, "assets/cards/a.jpg")
            share.apply(root)
            code, out = self.run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("card image assets/cards/a.jpg is also used by", out)

    def test_check_reports_orphaned_video_page(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.", body=VIDEO))
            card(root)
            card(root, "watch/a/card.jpg")
            card(root, "watch/b/card.jpg")
            share.apply(root)
            page = root / "index.html"
            page.write_text(page.read_text().replace("films/a.mp4", "films/b.mp4"))
            share.apply(root)
            code, out = self.run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("watch/a/index.html: video page has no source video", out)

    def test_check_reports_two_videos_sharing_a_video_page(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            write(root, "index.html", PAGE.format(title="Home", desc="Home page.", body=VIDEO))
            card(root)
            card(root, "watch/a/card.jpg")
            share.apply(root)
            page = root / "index.html"
            page.write_text(page.read_text().replace(
                "</main>",
                '<h2 id="second">Second</h2>' + VIDEO.replace("films/a.mp4", "other/a.mp4")
                .replace('aria-label="Clip one"', 'aria-label="Clip two"')
                + "<!-- share:bar video -->x<!-- /share:bar -->\n</main>"))
            code, out = self.run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("shares page watch/a/index.html", out)


if __name__ == "__main__":
    unittest.main()
