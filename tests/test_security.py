"""Security regression tests for site scripts. Run: python3 -m unittest tests/test_security.py"""
import base64
import datetime as dt
import json
import os
import pathlib
import pickle
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_orphans  # noqa: E402
import share  # noqa: E402

GIF = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==")
PAGE = "<html><head><title>Outside</title></head><body><main><p>untouched</p></main></body></html>"


class SymlinkBoundary(unittest.TestCase):
    def make(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        outside = pathlib.Path(d.name) / "outside.html"
        outside.write_text(PAGE)
        (root / "evil.html").symlink_to(outside)
        (root / "index.html").write_text("<html><head><title>Home</title></head><body><main><p>hi</p></main></body></html>")
        for name in ("home.jpg", "evil.jpg"):
            (root / "assets" / "cards" / name).write_bytes(GIF)
        return d, root, outside

    def test_share_apply_never_rewrites_file_outside_site(self):
        d, root, outside = self.make()
        try:
            self.assertEqual([p.name for p in share.pages(root)], ["index.html"])
            share.apply(root)
            self.assertEqual(outside.read_text(), PAGE)
        finally:
            d.cleanup()

    def test_check_orphans_ignores_symlink_outside_site(self):
        d, root, outside = self.make()
        try:
            (root / "index.html").write_text('<html><body><a href="evil.html">x</a></body></html>')
            p = subprocess.run([sys.executable, str(SCRIPTS / "check_orphans.py"), "--report", str(root)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0)
            self.assertNotIn("evil.html", p.stdout)
        finally:
            d.cleanup()


class CheckOrphansBoundary(unittest.TestCase):
    def test_resolve_rejects_traversal_outside_site(self):
        d, root, outside = SymlinkBoundary().make()
        try:
            self.assertIsNone(check_orphans.resolve(str(root), "index.html", "evil.html"))
            self.assertIsNone(check_orphans.resolve(str(root), "index.html", "%2e%2e/outside.html"))
        finally:
            outside.unlink()
            d.cleanup()

    def test_symlinked_index_outside_site_fails_instead_of_passing_empty(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        root.mkdir()
        outside = pathlib.Path(d.name) / "outside.html"
        outside.write_text(PAGE)
        (root / "index.html").symlink_to(outside)
        try:
            p = subprocess.run([sys.executable, str(SCRIPTS / "check_orphans.py"), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("index.html is missing", p.stderr)
            self.assertNotIn("0 of 0", p.stdout)
        finally:
            d.cleanup()


class ShareOutput(unittest.TestCase):
    def test_watch_page_escapes_untrusted_video_fields(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        (root / "assets" / "cards" / "home.jpg").write_bytes(GIF)
        (root / "watch" / "a").mkdir(parents=True)
        (root / "watch" / "a" / "card.jpg").write_bytes(GIF)
        (root / "index.html").write_text(
            '<html><head><title>Home</title><link rel="icon" href="/favicon.ico" onload="alert(9)"></head>'
            '<body><main><h2 id=\'x" onmouseover="alert(4)\'>Clip</h2>'
            '<video controls poster=\'posters/a.png" onerror="alert(1)\' aria-label="Clip" width="1280" height="720" lang=\'en" onload="alert(2)\'>'
            '<source src="films/a.mp4" type="video/mp4">'
            '<track kind="captions" src="captions/en.vtt" onerror="alert(3)">'
            '</video></main></body></html>')
        try:
            share.apply(root)
            doc = (root / "watch" / "a" / "index.html").read_text()
            for payload in ('onerror="alert(1)"', 'onload="alert(2)"', 'onerror="alert(3)"',
                            'onmouseover="alert(4)"', 'onload="alert(9)"'):
                self.assertNotIn(payload, doc)
            self.assertIn('&quot; onerror=&quot;', doc)
            self.assertIn('src="../../captions/en.vtt"', doc)
            self.assertNotIn(' default', doc.split("<track", 1)[1].split(">", 1)[0])
        finally:
            d.cleanup()

    def test_duplicate_video_attributes_use_the_first_like_a_browser(self):
        videos = share.videos(
            '<h2 id="clip">Clip</h2><video aria-label="Clip" poster="first.png" poster="second.png">'
            '<source src="film.mp4" type="video/mp4"></video>')
        self.assertEqual(videos[0]["poster"], "first.png")
        tag = '<meta property="og:title" property="x" content="bad">'
        self.assertEqual(share.attrs(tag)["property"], "og:title")
        self.assertTrue(share._share_meta_tag(tag))

    def test_watch_page_keeps_only_google_fonts_and_local_head_links(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        (root / "assets" / "cards" / "home.jpg").write_bytes(GIF)
        (root / "watch" / "a").mkdir(parents=True)
        (root / "watch" / "a" / "card.jpg").write_bytes(GIF)
        (root / "index.html").write_text(
            '<html><head><title>Home</title>'
            '<link rel="icon" href="https://evil.test/track.png">'
            '<link rel="preconnect" href="https://evil.test">'
            '<link href="https://fonts.evil.test/x.css" rel="stylesheet">'
            '<link rel="preconnect" href="https://fonts.googleapis.com">'
            '<link href="https://fonts.googleapis.com/css2?family=Archivo" rel="stylesheet">'
            '</head><body><main><h2>Clip</h2>'
            '<video poster="posters/a.png" aria-label="Clip"><source src="films/a.mp4" type="video/mp4"></video>'
            '</main></body></html>')
        try:
            share.apply(root)
            doc = (root / "watch" / "a" / "index.html").read_text()
            self.assertNotIn("evil.test", doc)
            self.assertIn("fonts.googleapis.com", doc)
        finally:
            d.cleanup()

    def test_watch_page_copies_only_the_icon_tag_from_head(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        (root / "assets" / "cards" / "home.jpg").write_bytes(GIF)
        (root / "watch" / "a").mkdir(parents=True)
        (root / "watch" / "a" / "card.jpg").write_bytes(GIF)
        (root / "index.html").write_text(
            '<html><head><title>Home</title><link rel="icon" href="/favicon.ico" onload="alert(9)">'
            '<script>alert(7)</script></head><body><main><h2>Clip</h2>'
            '<video poster="posters/a.png" aria-label="Clip"><source src="films/a.mp4" type="video/mp4"></video>'
            '</main></body></html>')
        try:
            share.apply(root)
            doc = (root / "watch" / "a" / "index.html").read_text()
            self.assertNotIn("alert(7)", doc)
            self.assertNotIn("onload", doc)
        finally:
            d.cleanup()

    def test_apply_preserves_file_mode(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        (root / "assets" / "cards" / "home.jpg").write_bytes(GIF)
        page = root / "index.html"
        page.write_text("<html><head><title>Home</title></head><body><main><p>hi</p></main></body></html>")
        page.chmod(0o644)
        try:
            share.apply(root)
            self.assertEqual(page.stat().st_mode & 0o777, 0o644)
        finally:
            d.cleanup()

    def test_apply_does_not_write_watch_page_through_symlink_outside(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        (root / "assets" / "cards" / "home.jpg").write_bytes(GIF)
        (root / "watch" / "a").mkdir(parents=True)
        outside = pathlib.Path(d.name) / "outside.html"
        outside.write_text(PAGE)
        (root / "watch" / "a" / "index.html").symlink_to(outside)
        (root / "index.html").write_text(
            '<html><head><title>Home</title></head><body><main><h2>Clip</h2>'
            '<video poster="posters/a.png" aria-label="Clip"><source src="films/a.mp4" type="video/mp4"></video>'
            '</main></body></html>')
        try:
            share.apply(root)
            self.assertEqual(outside.read_text(), PAGE)
        finally:
            d.cleanup()

    def test_card_symlink_outside_is_not_hashed_or_accepted_by_check(self):
        from PIL import Image
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        outside = pathlib.Path(d.name) / "outside.jpg"
        Image.new("RGB", (600, 300)).save(outside)
        (root / "assets" / "cards" / "home.jpg").symlink_to(outside)
        page = root / "index.html"
        page.write_text("<html><head><title>Home</title></head><body><main><p>hi</p></main></body></html>")
        before = page.read_text()
        try:
            with self.assertRaises(SystemExit):
                share.apply(root)
            self.assertEqual(page.read_text(), before)
            self.assertEqual(share.check(root), 1)
        finally:
            d.cleanup()

    def test_cards_does_not_follow_dangling_card_symlink_outside(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        outside = pathlib.Path(d.name) / "outside" / "home.jpg"
        (root / "assets" / "cards" / "home.jpg").symlink_to(outside)
        (root / "index.html").write_text(
            '<html><head><title>Home</title></head><body><main><p>hi</p></main></body></html>')
        try:
            share.cards(root)
            self.assertFalse(outside.exists())
        finally:
            d.cleanup()

    def test_dotdot_named_page_watch_dir_stays_under_watch(self):
        d = tempfile.TemporaryDirectory()
        root = pathlib.Path(d.name) / "site"
        (root / "assets" / "cards").mkdir(parents=True)
        (root / "assets" / "cards" / "page.jpg").write_bytes(GIF)
        (root / "watch" / "page" / "scripts").mkdir(parents=True)
        (root / "watch" / "page" / "scripts" / "card.jpg").write_bytes(GIF)
        victim = root / "scripts" / "index.html"
        victim.parent.mkdir()
        victim.write_text(PAGE)
        page = root / "...html"
        page.write_text(
            '<html><head><title>Evil</title></head><body><main><h2 id="v">Clip</h2>'
            '<video poster="p.png" aria-label="Clip"><source src="films/scripts.mp4" type="video/mp4"></video>'
            '</main></body></html>')
        try:
            share.apply(root)
            self.assertEqual(victim.read_text(), PAGE)
            self.assertIn("<title>Clip", (root / "watch" / "page" / "scripts" / "index.html").read_text())
        finally:
            d.cleanup()


class MirrorRestyle(unittest.TestCase):
    def test_colours_become_tokens_but_class_names_keep_matching(self):
        from pathlib import Path

        import mirror_eth2_articles as m
        css = m.restyle(".bg-\\[\\#a855f7\\]{background:rgb(168 85 247/1);color:#a855f7}")
        self.assertEqual(css, ".bg-\\[\\#a855f7\\]{background:rgb(var(--accent-ink-rgb)/1);color:var(--accent-ink)}")
        parser = m.ArticleMirror("https://example.test", "https://example.test", "slug", Path("unused"))
        parser.feed('<a class="text-[#e5726e]" href="#fafafa" id="x" style="color:#e5726e">#fafafa</a>')
        self.assertEqual("".join(parser.output),
                         '<a class="text-[#e5726e]" href="#fafafa" id="x" style="color:var(--accent-ink)">#fafafa</a>')


class MirrorSanitizer(unittest.TestCase):
    def test_drops_script_and_srcdoc(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<main><iframe srcdoc="<script>alert(1)</script>"></iframe>'
                        '<script src="https://evil.test/x.js"></script>'
                        '<script>alert(2)</script><p>ok</p></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("srcdoc", out)
            self.assertNotIn("<script", out.lower())
            self.assertNotIn("alert(2)", out)
            self.assertIn("<p>ok</p>", out)

    def test_drops_noscript_markup_a_browser_reads_as_raw_text(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            # With scripting on, the browser ends <noscript> at the first </noscript>, even inside a quoted attribute.
            parser.feed('<main><noscript><p title="</noscript><img src=x onerror=alert(1)>"></noscript>'
                        '<p>ok</p></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("onerror", out)
            self.assertNotIn("<img", out)
            self.assertIn("<p>ok</p>", out)

    def test_attributes_cannot_close_a_raw_text_element(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            for tag in ("style", "iframe", "textarea", "title", "xmp", "noembed", "noframes"):
                parser.feed(f'<{tag}/><img title="</{tag}><img src=x onerror=alert(1)>">')
            parser.close()
            self.assertNotIn("<img src=x", "".join(parser.output))

    def test_self_closed_plaintext_still_swallows_the_rest_as_text(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<main><plaintext/><img src=x onerror=alert(1)></plaintext><p>after</p></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("<img", out)
            self.assertNotIn("<p>after</p>", out)

    def test_self_closed_raw_text_elements_still_swallow_the_rest_as_text(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<main><style/><img src=x onerror=alert(1)></style>'
                        '<noscript/><img src=x onerror=alert(2)></noscript>'
                        '<script/>alert(3)</script><p>ok</p></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("<img", out)
            self.assertNotIn("alert(2)", out)
            self.assertNotIn("alert(3)", out)
            self.assertIn("<p>ok</p>", out)

    def test_raw_text_nested_in_noscript_does_not_swallow_the_page(self):
        from mirror_eth2_articles import ArticleMirror
        for inner in ("style", "script"):
            with self.subTest(inner=inner), tempfile.TemporaryDirectory() as d:
                parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
                parser.feed(f'<main><noscript><{inner}></noscript><p>ok</p></main>')
                parser.close()
                out = "".join(parser.output)
                self.assertIn("<p>ok</p></main>", out)

    def test_drops_comments_a_browser_closes_early(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            # HTMLParser keeps <!--> open, but a browser closes it there, so its text would become markup.
            parser.feed('<main><!--><script>alert(1)</script>--><p>ok</p></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("script", out.lower())
            self.assertNotIn("alert", out)
            self.assertIn("<p>ok</p>", out)

    def test_removals_cannot_join_text_into_a_tag(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<!DOCTYPE html><main><<!--x-->img src=x onerror=a()><<script></script>b>'
                        '<svg><style><img onerror=c()></style></svg><style>@media (width<9px){}</style>'
                        '<meta http-equiv="refresh" http-equiv="x" content="0"><title>a <b></title></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("<img", out)
            self.assertNotIn("<b>", out)
            self.assertIn("<!DOCTYPE html>", out)
            self.assertIn("(width<9px)", out)
            self.assertNotIn("refresh", out)
            self.assertIn("<title>a &lt;b></title>", out)

    def test_fetch_refuses_local_file_url(self):
        import mirror_eth2_articles as m
        with self.assertRaises(ValueError):
            m.fetch("file:///etc/hostname")

    def test_mirror_refuses_a_stylesheet_from_another_origin(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            with self.assertRaises(ValueError):
                parser.feed('<main><link rel="stylesheet" href="https://evil.test/x.css"></main>')

    def test_shared_css_replaces_symlink_instead_of_following_it(self):
        import mirror_eth2_articles as m
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            assets = pathlib.Path(d) / "assets"
            assets.mkdir()
            victim = pathlib.Path(d) / "victim.css"
            victim.write_text("ORIGINAL")
            (assets / "style.css").symlink_to(victim)
            m.fetch.cache_clear()
            try:
                with mock.patch.object(m, "fetch", return_value=b"body{}"):
                    m.shared_css("/style.css", "https://example.test", "https://example.test", assets)
                self.assertEqual(victim.read_text(), "ORIGINAL")
                self.assertEqual((assets / "style.css").read_text(), "body{}")
            finally:
                m.fetch.cache_clear()

    def test_mirror_replaces_symlinked_output_instead_of_following_it(self):
        import mirror_eth2_articles as m
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            out = root / "out"
            victim = root / "victim.html"
            victim.write_text("ORIGINAL")
            (out / "a").mkdir(parents=True)
            (out / "a" / "index.html").symlink_to(victim)
            page = b"<html><head><title>Title</title></head><body><main><p>hi</p></main></body></html>"
            with mock.patch.object(m, "ARTICLES", {"a": ("Title",)}), \
                    mock.patch.object(m, "fetch", return_value=page):
                m.mirror("https://example.test", "https://example.test", out)
            self.assertEqual(victim.read_text(), "ORIGINAL")
            self.assertFalse((out / "a" / "index.html").is_symlink())
            self.assertIn("<main><p>hi</p></main>", (out / "a" / "index.html").read_text())

    def test_mirror_refuses_symlinked_output_root(self):
        import mirror_eth2_articles as m
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            out = root / "out"
            out.symlink_to(root / "outside", target_is_directory=True)
            (root / "outside").mkdir()
            with self.assertRaises(ValueError):
                m.mirror("https://example.test", "https://example.test", out)
            self.assertEqual(list((root / "outside").iterdir()), [])

    def test_mirror_refuses_symlink_loop_output_root(self):
        import mirror_eth2_articles as m
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "out"
            out.symlink_to(out)
            with self.assertRaisesRegex(ValueError, "refusing symlinked output path"):
                m.mirror("https://example.test", "https://example.test", out)

    def test_drops_event_handlers_and_javascript_urls(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<main><img src="/a.png" onerror="alert(1)">'
                        '<a href="javascript:alert(2)">x</a>'
                        '<a href="java&#115;cript:alert(3)">y</a>'
                        '<a href="/ok">ok</a></main>')
            parser.close()
            out = "".join(parser.output)
            self.assertNotIn("onerror", out)
            self.assertNotIn("javascript:", out.lower())
            self.assertNotIn("java&#115;cript:", out)
            self.assertIn('href="https://example.test/ok"', out)


class MeshproofEscaping(unittest.TestCase):
    def test_price_cell_and_date_escape_data(self):
        import build_meshproof as bm
        self.assertNotIn("<img", bm.price_cell({"price": {"in": 1, "out": 2, "currency": "<img src=x onerror=alert(1)>"}})[0])
        self.assertNotIn("<img", bm.price_date({"price": {"date": "2026-12-15", "time": "<img src=x onerror=alert(1)>"}})[0])


class CleanTag(unittest.TestCase):
    def test_neutralizes_unquoted_and_entity_split_schemes(self):
        for tag, want in [
            ("<a href=javascript:alert(1)>", '<a href="#">'),
            ('<a href="java&#9;script:x">', '<a href="#">'),
            ('<a href="java&#x0A;script:x" class=k>', '<a href="#" class=k>'),
            ("<img src=x onerror=alert(1)/>", "<img src=x />"),
        ]:
            self.assertEqual(share.clean_tag(tag), want)

    def test_leaves_benign_attribute_values_alone(self):
        for tag in ['<p title="go onward = now">', '<a title="a onerror=b">', '<a href="/x" class="one">',
                    '<a data-on="yes" title="on the way">', '<img src="data:image/png;base64,AA">',
                    '<link rel="icon" href="data:image/svg+xml,%3Csvg%3E">']:
            self.assertEqual(share.clean_tag(tag), tag)

    def test_drops_meta_refresh_with_an_unquoted_http_equiv(self):
        for tag in ('<meta http-equiv=refresh content="0;url=https://evil.test/">',
                    '<meta HTTP-EQUIV = refresh content="0;url=javascript:alert(1)">'):
            self.assertEqual(share.clean_tag(tag), "")

    def test_drops_srcdoc_and_object_data_urls(self):
        cleaned = share.clean_tag('<iframe srcdoc="<script>x</script>" src="/a"></iframe>')
        self.assertNotIn("srcdoc", cleaned)
        self.assertIn('src="/a"', cleaned)
        self.assertEqual(share.clean_tag('<object data="javascript:alert(1)"></object>'),
                         '<object data="#"></object>')

    def test_duplicate_attributes_cannot_hide_a_target_or_stylesheet(self):
        self.assertEqual(share.clean_tag('<animate attributeName="href" attributeName="fill" to="javascript:alert(1)">'), "")
        from mirror_eth2_articles import ArticleMirror, shared_css
        with tempfile.TemporaryDirectory() as d:
            assets = pathlib.Path(d) / "assets"
            parser = ArticleMirror("https://example.test", "https://example.test", "x", assets)
            with self.assertRaises(ValueError):
                parser.feed('<link rel="stylesheet" href="https://evil.test/x.css" rel="icon">')
            with self.assertRaises(ValueError):
                shared_css("http://example.test/x.css", "https://example.test", "https://example.test", assets)

    def test_blocks_svg_data_documents_outside_images_and_drops_base_and_refresh(self):
        for tag in ('<iframe src="data:image/svg+xml,<svg onload=alert(1)>"></iframe>',
                    '<embed src="data:image/svg+xml,<svg onload=alert(1)>">',
                    '<a href="data:image/svg+xml,<svg onload=alert(1)>">x</a>'):
            self.assertNotIn("data:image/svg+xml", share.clean_tag(tag))
        self.assertEqual(share.clean_tag('<img src="data:image/svg+xml,<svg/>">'),
                         '<img src="data:image/svg+xml,<svg/>">')
        self.assertEqual(share.clean_tag('<base href="https://evil.test/">'), "")
        self.assertEqual(share.clean_tag('<meta http-equiv="refresh" content="0;url=https://evil.test/">'), "")
        self.assertEqual(share.clean_tag('<meta name="description" content="ok">'),
                         '<meta name="description" content="ok">')


class LocalFileBoundaries(unittest.TestCase):
    def test_seo_does_not_read_or_rewrite_symlinked_page_outside_root(self):
        import seo
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = pathlib.Path(d).parent / (pathlib.Path(d).name + "-outside.html")
            try:
                outside.write_text('<html><head><title>Secret</title><meta name="description" content="SECRET">'
                                    '<link rel="canonical" href="https://x/"><meta property="og:image" content="i"></head></html>')
                head = '<html><head><title>%s</title><meta name="description" content="%s">%s</head></html>'
                for rel in ("index.html", "research.html", "portfolio.html"):
                    (root / rel).write_text(head % (rel, rel, '<link rel="canonical" href="https://chimericlabs.xyz/">'))
                (root / "research" / "wren" / "jobs").mkdir(parents=True)
                (root / "research" / "wren" / "jobs" / "index.html").write_text(
                    head % ("J", "J", '<link rel="canonical" href="https://chimericlabs.xyz/research/wren/jobs/"><meta property="og:image" content="i">'))
                (root / "research" / "x").mkdir(parents=True)
                (root / "research" / "x" / "index.html").symlink_to(outside)
                for name in ("llms.txt", "robots.txt"):
                    (root / name).write_text("")
                (root / "sitemap.xml").write_text("<urlset></urlset>")
                before = outside.read_text()
                with mock.patch.object(seo, "ROOT", root):
                    self.assertEqual(seo.run(True), 0)
                self.assertEqual(outside.read_text(), before)
                self.assertNotIn("SECRET", (root / "llms.txt").read_text())
            finally:
                outside.unlink(missing_ok=True)

    def test_portfolio_inventory_drops_non_https_links_and_symlinked_output(self):
        import portfolio_inventory as pi
        from unittest import mock
        out = pi.noscript([{"html_url": "javascript:alert(1)", "name": "x", "archived": False},
                           {"html_url": "https://github.com/chimera-defi/x", "name": "x", "archived": False}])
        self.assertNotIn("javascript:", out)
        self.assertIn('href="https://github.com/chimera-defi/x"', out)
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = pathlib.Path(d).parent / (pathlib.Path(d).name + "-portfolio.html")
            try:
                outside.write_text("ORIGINAL")
                (root / "portfolio.html").symlink_to(outside)
                (root / "index.html").write_text(
                    '<div class="band-ro">0</div>\n<div class="fl-label band-cap">Original public repos on GitHub</div>')
                cwd = os.getcwd()
                try:
                    os.chdir(root)
                    with self.assertRaises(SystemExit) as cm, mock.patch.object(pi, "fetch", return_value=[]):
                        pi.main("--write")
                    self.assertIn("outside", str(cm.exception))
                finally:
                    os.chdir(cwd)
                self.assertEqual(outside.read_text(), "ORIGINAL")
            finally:
                outside.unlink(missing_ok=True)

    def test_agent_speed_builder_does_not_write_through_symlink_outside_repo(self):
        import build_agent_speed_page as bs
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = pathlib.Path(d).parent / (pathlib.Path(d).name + "-speed.html")
            try:
                outside.write_text("ORIGINAL")
                (root / "research" / "agent-swarm-speed").mkdir(parents=True)
                (root / "research" / "agent-swarm-speed" / "index.html").symlink_to(outside)
                with mock.patch.object(bs, "DIR", root / "research" / "agent-swarm-speed"), \
                        mock.patch.object(bs, "build", return_value="NEW"), \
                        mock.patch.object(sys, "argv", ["build_agent_speed_page.py"]):
                    with self.assertRaises(SystemExit):
                        bs.main()
                self.assertEqual(outside.read_text(), "ORIGINAL")
            finally:
                outside.unlink(missing_ok=True)

    def test_filmkit_builder_does_not_write_through_symlink_outside_repo(self):
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            film = {"id": "f1", "title": "Film", "mp4": "f1.mp4", "poster": "f1.jpg", "w": 10, "h": 20,
                    "seconds": 4.0, "aspect": "1:2", "line": "A line.", "credits": "Someone."}
            page = '<head><meta name="description" content="old"></head><body>' \
                   '<!-- gen:toc -->x<!-- /gen:toc --><!-- gen:count -->x<!-- /gen:count -->' \
                   '<!-- gen:films -->x<!-- /gen:films --></body>'
            filmdir = root / "research" / "filmkit"
            filmdir.mkdir(parents=True)
            (filmdir / "films.json").write_text(json.dumps({"description": "d", "films": [film]}))
            (filmdir / "f1.mp4").write_text("x")
            (filmdir / "f1.jpg").write_text("x")
            outside = pathlib.Path(d).parent / (pathlib.Path(d).name + "-film.html")
            try:
                outside.write_text(page)
                (filmdir / "index.html").symlink_to(outside)
                before = outside.read_text()
                with mock.patch.object(bf, "ROOT", root), mock.patch.object(bf, "DIR", filmdir), \
                        mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                    with self.assertRaises(SystemExit):
                        bf.main()
                self.assertEqual(outside.read_text(), before)
            finally:
                outside.unlink(missing_ok=True)

    def test_safe_write_replaces_symlink_instead_of_following_it(self):
        from safe_write import write_text
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            victim = root / "victim.txt"
            victim.write_text("ORIGINAL")
            target = root / "out.txt"
            target.symlink_to(victim)
            target.chmod(0o644)
            write_text(target, "NEW")
            self.assertEqual(victim.read_text(), "ORIGINAL")
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.read_text(), "NEW")
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)

    def test_safe_write_refuses_a_symlinked_parent_directory(self):
        from safe_write import write_text
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = root / "outside"
            (outside / "sub").mkdir(parents=True)
            (root / "site").mkdir()
            (root / "site" / "link").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                write_text(root / "site" / "link" / "sub" / "pwn.txt", "PWNED")
            self.assertEqual(list((outside / "sub").iterdir()), [])

    def test_safe_write_refuses_a_symlink_loop_parent_directory(self):
        from safe_write import check_input, write_text
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "site").mkdir()
            loop = root / "site" / "loop"
            loop.symlink_to(loop)
            with self.assertRaisesRegex(ValueError, "symlinked directory"):
                write_text(loop / "sub" / "pwn.txt", "PWNED")
            with self.assertRaisesRegex(ValueError, "symlinked directory"):
                check_input(loop / "sub" / "data.csv")
            with self.assertRaisesRegex(ValueError, "symlinked directory"):
                write_text(loop / ".." / "pwn.txt", "PWNED")
            with self.assertRaisesRegex(ValueError, "symlinked directory"):
                check_input(loop / ".." / "data.csv")

    def test_is_inside_refuses_hardlinked_file_outside_root(self):
        from safe_write import is_inside
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "site"
            root.mkdir()
            secret = pathlib.Path(d) / "secret.txt"
            secret.write_text("SECRET")
            os.link(secret, root / "page.html")
            self.assertFalse(is_inside(root, root / "page.html"))

    def test_share_atomic_save_refuses_a_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = root / "outside"
            (outside / "sub").mkdir(parents=True)
            (root / "site").mkdir()
            (root / "site" / "link").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                share.atomic_save(root / "site" / "link" / "sub" / "out.txt",
                                  lambda tmp: tmp.write_text("PWNED"))
            self.assertEqual(list((outside / "sub").iterdir()), [])

    def test_sync_handoff_skips_hardlinked_source(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            acq, handoff = root / "acq", root / "handoff"
            acq.mkdir()
            handoff.mkdir()
            secret = root / "secret.txt"
            secret.write_text("SECRET\n")
            os.link(secret, acq / "report.txt")
            (handoff / "report.txt").write_text("old\n")
            p = subprocess.run([sys.executable, "-I", str(REPO / "scripts/token-usage/sync_handoff.py"),
                                str(acq), str(handoff)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual((handoff / "report.txt").read_text(), "old\n")

    def test_snapshot_weekly_refuses_a_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = root / "outside"
            outside.mkdir()
            today = dt.datetime.now(dt.timezone.utc).date().isoformat()
            cols = ("date,week_reset,percent_used,fable_percent,split_claude_code,split_chats,"
                    "split_cowork,split_other,sampled_at")
            victim = outside / "weekly_limit.csv"
            # The short second row is rewritten with every column by the old code, so an overwrite is visible.
            victim.write_text(cols + "\n" + f"{today},2026-12-20T00:00:00+00:00,50,,,,,,\n" + "2020-01-01,short\n")
            before = victim.read_text()
            (root / "link").symlink_to(outside, target_is_directory=True)
            p = subprocess.run([sys.executable, "-I", str(REPO / "scripts/token-usage/snapshot_weekly.py"),
                                "--csv", str(root / "link" / "weekly_limit.csv")], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("symlinked directory", p.stderr)
            self.assertEqual(victim.read_text(), before)

    def test_commit_sweep_does_not_unpickle_cache(self):
        with tempfile.TemporaryDirectory() as d:
            home = pathlib.Path(d) / "home"
            cache = home / ".cache" / "token-usage" / "commit_rows.pkl"
            cache.parent.mkdir(parents=True)
            marker = pathlib.Path(d) / "pwned"

            class Evil:
                def __reduce__(self):
                    return (open, (str(marker), "w"))

            cache.write_bytes(pickle.dumps({"ver": "x", "rows": Evil()}))
            env = dict(os.environ, HOME=str(home))
            p = subprocess.run([sys.executable, str(REPO / "scripts/token-usage/commit_sweep.py"),
                                str(pathlib.Path(d) / "out.csv"), "--roots", str(home)],
                               capture_output=True, text=True, env=env)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertFalse(marker.exists())

    def test_snapshot_weekly_does_not_overwrite_through_tmp_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            victim = root / "victim.txt"
            victim.write_text("ORIGINAL")
            today = dt.datetime.now(dt.timezone.utc).date().isoformat()
            target = root / "weekly_limit.csv"
            cols = ("date,week_reset,percent_used,fable_percent,split_claude_code,split_chats,"
                    "split_cowork,split_other,sampled_at")
            target.write_text(cols + "\n" + f"{today},2026-12-20T00:00:00+00:00,50,,,,,,\n")
            (root / "weekly_limit.tmp").symlink_to(victim)
            target.chmod(0o644)
            p = subprocess.run([sys.executable, "-I", str(REPO / "scripts/token-usage/snapshot_weekly.py"),
                                "--csv", str(target)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(victim.read_text(), "ORIGINAL")
            self.assertIn(today, target.read_text())
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)


class SqliteReadOnlyUri(unittest.TestCase):
    def test_encoded_path_reads_a_database_whose_name_holds_uri_characters(self):
        import sqlite3
        from safe_write import sqlite_uri
        sys.path.insert(0, str(SCRIPTS / "token-usage"))
        import delegate_yield
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "weird?dir#x%20.db"
            con = sqlite3.connect(path)
            con.execute("create table t(x)")
            con.execute("insert into t values (42)")
            con.commit()
            con.close()
            self.assertEqual(delegate_yield._sqlite_rows(str(path), "select x from t"), [(42,)])
            probe = sqlite3.connect(sqlite_uri(path), uri=True)
            try:
                self.assertEqual(probe.execute("select x from t").fetchone(), (42,))
            finally:
                probe.close()

    def test_sqlite_uri_refuses_a_symlinked_database_or_parent(self):
        from safe_write import sqlite_uri
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            real = root / "real.db"
            real.write_bytes(b"")
            link = root / "link.db"
            link.symlink_to(real)
            with self.assertRaises(ValueError):
                sqlite_uri(link)
            outside = root / "outside"
            outside.mkdir()
            (root / "through").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                sqlite_uri(root / "through" / "db.sqlite")

    def test_delegate_yield_refuses_symlinked_routing_and_cache(self):
        token_usage = str(SCRIPTS / "token-usage")
        if token_usage not in sys.path:
            sys.path.insert(0, token_usage)
        import delegate_yield
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = root / "outside_routing.json"
            outside.write_text(json.dumps({"lanes": {"x": {"trailer": "T",
                                                           "trailer_by_model": {"model-x": "Leaked Outside Model"}}}}))
            cfg = root / "cfg"
            cfg.mkdir()
            link = cfg / "routing.json"
            link.symlink_to(outside)
            target = root / "outside_cache.json"
            target.write_text(json.dumps({"secret": "from outside"}))
            cache_link = root / "cache.json"
            cache_link.symlink_to(target)
            old = os.environ.get("SWARM_ROUTING")
            os.environ["SWARM_ROUTING"] = str(link)
            try:
                self.assertEqual(delegate_yield.model_of_id("model-x"), "model-x")
            finally:
                if old is None:
                    os.environ.pop("SWARM_ROUTING", None)
                else:
                    os.environ["SWARM_ROUTING"] = old
            self.assertEqual(delegate_yield._load_json(str(cache_link)), {})


class FoundSitemapBoundary(unittest.TestCase):
    def test_fetch_refuses_cross_origin_redirect_before_following(self):
        import found
        handler = found._SameOriginRedirectHandler()
        req = found.Request("https://example.test/a/")
        with self.assertRaises(ValueError):
            handler.redirect_request(req, None, 302, "Found", {}, "https://internal.example/x")
        self.assertEqual(handler.redirect_request(req, None, 302, "Found", {},
                                                   "https://example.test/b/").full_url,
                         "https://example.test/b/")

    def test_apply_refuses_symlinked_sitemap_outside_site(self):
        import found
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "site"
            root.mkdir()
            outside = pathlib.Path(d) / "outside.xml"
            outside.write_text("<keep/>")
            (root / "sitemap.xml").symlink_to(outside)
            (root / "index.html").write_text("<html><head><title>Home</title></head><body></body></html>")
            with self.assertRaises(ValueError):
                found.apply_cmd(root, "https://example.test/", None)
            self.assertEqual(outside.read_text(), "<keep/>")

    def test_apply_skips_unquoted_robots_noindex(self):
        import found
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "index.html").write_text("<html><head><title>H</title><meta name=description content=d><meta name=robots content=noindex></head><body></body></html>")
            src = (root / "index.html").read_text()
            found.apply_cmd(root, "https://example.test/", None)
            self.assertEqual((root / "index.html").read_text(), src)

    def test_directory_urls_map_to_index_html(self):
        import found
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "research" / "a").mkdir(parents=True)
            for p in (root / "index.html", root / "research" / "a" / "index.html"):
                p.write_text("x")
            base = "https://example.test/"
            self.assertEqual(found.source_rel(root, base, base), "index.html")
            self.assertEqual(found.source_rel(root, base + "research/a/", base), "research/a/index.html")
            self.assertEqual(found.source_rel(root, base + "research/a", base), "research/a/index.html")

    def test_audit_fetch_stays_on_site_and_http_only(self):
        import found
        from unittest import mock
        calls = []
        pages = {
            "https://example.test/sitemap.xml": ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                                 "<url><loc>https://example.test/a/</loc></url>"
                                                 "<url><loc>http://internal.example/x</loc></url></urlset>"),
            "https://example.test/a/": '<html><head><title>A</title><meta name="description" content="a">'
                                       '<link rel="canonical" href="https://example.test/a/"></head><body></body></html>',
        }

        def fake_urlopen(req, timeout=None):
            url = getattr(req, "full_url", req)
            calls.append(url)
            body = pages.get(url.split("?", 1)[0], "").encode()

            class R:
                status = 200
                def read(self):
                    return body
                def geturl(self):
                    return url
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            return R()

        with mock.patch.object(found, "urlopen", fake_urlopen):
            found.audit_cmd("https://example.test/")
            found.fetch("file:///etc/hostname")
        self.assertNotIn("http://internal.example/x", calls)
        self.assertFalse(any(u.startswith("file:") for u in calls))

    def test_audit_fetch_stays_on_site_and_http_only(self):
        import found
        from unittest import mock
        calls = []
        pages = {
            "https://example.test/sitemap.xml": ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                                 "<url><loc>https://example.test/a/</loc></url>"
                                                 "<url><loc>http://internal.example/x</loc></url></urlset>"),
            "https://example.test/a/": '<html><head><title>A</title><meta name="description" content="a">'
                                       '<link rel="canonical" href="https://example.test/a/"></head><body></body></html>',
        }

        def fake_urlopen(req, timeout=None):
            url = getattr(req, "full_url", req)
            calls.append(url)
            body = pages.get(url.split("?", 1)[0], "").encode()

            class R:
                status = 200
                def read(self):
                    return body
                def geturl(self):
                    return url
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            return R()

        with mock.patch.object(found, "urlopen", fake_urlopen):
            found.audit_cmd("https://example.test/")
            found.fetch("file:///etc/hostname")
        self.assertNotIn("http://internal.example/x", calls)
        self.assertFalse(any(u.startswith("file:") for u in calls))

    def test_audit_flags_mixed_case_robots_noindex(self):
        import found
        from unittest import mock
        pages = {
            "https://example.test/sitemap.xml": ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                                 "<url><loc>https://example.test/a/</loc></url></urlset>"),
            "https://example.test/a/": '<html><head><title>A</title><meta name="description" content="a">'
                                       '<meta name="Robots" content="noindex">'
                                       '<link rel="canonical" href="https://example.test/a/"></head><body></body></html>',
        }

        def fake_urlopen(req, timeout=None):
            url = getattr(req, "full_url", req)
            body = pages.get(url.split("?", 1)[0], "").encode()

            class R:
                status = 200
                def read(self):
                    return body
                def geturl(self):
                    return url
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            return R()

        with mock.patch.object(found, "urlopen", fake_urlopen):
            self.assertEqual(found.audit_cmd("https://example.test/"), 1)



    def test_audit_accepts_mixed_case_description_meta(self):
        import found
        from unittest import mock
        pages = {
            "https://example.test/sitemap.xml": ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                                 "<url><loc>https://example.test/a/</loc></url></urlset>"),
            "https://example.test/a/": '<html><head><title>A</title><meta name="Description" content="a">'
                                       '<link rel="canonical" href="https://example.test/a/"></head><body></body></html>',
        }

        def fake_urlopen(req, timeout=None):
            url = getattr(req, "full_url", req)
            body = pages.get(url.split("?", 1)[0], "").encode()

            class R:
                status = 200
                def read(self):
                    return body
                def geturl(self):
                    return url
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            return R()

        with mock.patch.object(found, "urlopen", fake_urlopen):
            self.assertEqual(found.audit_cmd("https://example.test/"), 0)

    def test_audit_accepts_unquoted_canonical_rel(self):
        import found
        from unittest import mock
        pages = {
            "https://example.test/sitemap.xml": ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                                 "<url><loc>https://example.test/a/</loc></url></urlset>"),
            "https://example.test/a/": '<html><head><title>A</title><meta name="description" content="a">'
                                       '<link rel=canonical href="https://example.test/a/"></head><body></body></html>',
        }

        def fake_urlopen(req, timeout=None):
            url = getattr(req, "full_url", req)
            body = pages.get(url.split("?", 1)[0], "").encode()

            class R:
                status = 200
                def read(self):
                    return body
                def geturl(self):
                    return url
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            return R()

        with mock.patch.object(found, "urlopen", fake_urlopen):
            self.assertEqual(found.audit_cmd("https://example.test/"), 0)

    def test_apply_honors_mixed_case_description_meta(self):
        import found
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "research" / "a").mkdir(parents=True)
            (root / "index.html").write_text('<html><head><title>H</title><meta name="Description" content="home"></head><body></body></html>')
            (root / "research" / "a" / "index.html").write_text('<html><head><title>A</title><meta name="Description" content="a"><meta property="og:image" content="i.jpg"></head><body></body></html>')
            (root / "sitemap.xml").write_text('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.test/</loc></url></urlset>')
            found.apply_cmd(root, "https://example.test/", None)
            self.assertIn('"description": "a"', (root / "research" / "a" / "index.html").read_text())
            self.assertIn("https://example.test/research/a/", (root / "sitemap.xml").read_text())
            self.assertIn("<description>home</description>", (root / "feed.xml").read_text())

    def test_apply_skips_page_canonicalized_elsewhere_with_mixed_case_rel(self):
        import found
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "research" / "a").mkdir(parents=True)
            page = root / "research" / "a" / "index.html"
            page.write_text('<html><head><title>A</title><meta name="description" content="a">'
                            '<link rel="Canonical" href="https://other.test/x/"></head><body></body></html>')
            src = page.read_text()
            (root / "sitemap.xml").write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                              "<url><loc>https://example.test/</loc></url></urlset>")
            found.apply_cmd(root, "https://example.test/", None)
            self.assertEqual(page.read_text(), src)
            self.assertNotIn("research/a", (root / "feed.xml").read_text())
            self.assertNotIn("research/a", (root / "sitemap.xml").read_text())

    def test_apply_skips_page_canonicalized_elsewhere_with_unquoted_rel(self):
        import found
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "research" / "a").mkdir(parents=True)
            page = root / "research" / "a" / "index.html"
            page.write_text('<html><head><title>A</title><meta name="description" content="a">'
                            '<link rel=canonical href="https://other.test/x/"></head><body></body></html>')
            src = page.read_text()
            (root / "sitemap.xml").write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                              "<url><loc>https://example.test/</loc></url></urlset>")
            found.apply_cmd(root, "https://example.test/", None)
            self.assertEqual(page.read_text(), src)
            self.assertNotIn("research/a", (root / "feed.xml").read_text())
            self.assertNotIn("research/a", (root / "sitemap.xml").read_text())

    def test_ping_never_sends_base_url_userinfo_to_indexnow(self):
        import found
        from unittest import mock
        posts = []

        def fake_urlopen(req, timeout=None):
            if "indexnow" in req.full_url:
                posts.append(req.data.decode())
                status = 202
            else:
                status = 200
            body = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"/>'

            class R:
                def read(self):
                    return body
                def geturl(self):
                    return req.full_url
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            R.status = status
            return R()

        with mock.patch.object(found, "urlopen", fake_urlopen):
            found.ping_cmd("https://user:sekret@example.test/", "k", "")
        self.assertEqual(len(posts), 1)
        self.assertNotIn("sekret", posts[0])
        self.assertIn('"host": "example.test"', posts[0])
        self.assertIn("https://example.test/k.txt", posts[0])


class ExplainerCopySymlinkInput(unittest.TestCase):
    def test_refuses_symlinked_stylesheet_and_font_inside_site(self):
        import build_explainer_copy as bec
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "assets" / "fonts").mkdir(parents=True)
            (root / "assets" / "real.css").write_text("body{src:url(fonts/f.woff2)}")
            (root / "assets" / "share.css").symlink_to("real.css")
            (root / "assets" / "fonts" / "real.woff2").write_bytes(b"font")
            (root / "assets" / "fonts" / "f.woff2").symlink_to("real.woff2")
            old, bec.ROOT = bec.ROOT, root
            try:
                with self.assertRaisesRegex(ValueError, "symlinked input"):
                    bec.inline_css("assets/share.css")
                with self.assertRaisesRegex(ValueError, "symlinked input"):
                    bec.inline_css("assets/real.css")
            finally:
                bec.ROOT = old


if __name__ == "__main__":
    unittest.main()
