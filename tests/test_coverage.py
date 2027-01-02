#!/usr/bin/env python3
"""Coverage tests for deploy-gating builders and helpers. Run: python3 -m pytest -q tests/test_coverage.py"""
import copy
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_building_page as bp  # noqa: E402
import build_explainer_copy as bec  # noqa: E402
import build_filmkit_page as bf  # noqa: E402
import build_meshproof as bm  # noqa: E402
import check_wren_jobs as cwj  # noqa: E402
import portfolio_inventory as pi  # noqa: E402
import share  # noqa: E402


@contextmanager
def in_dir(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


class BuildingPageCharts(unittest.TestCase):
    def test_zero_total_and_empty_slices_do_not_divide_by_zero(self):
        self.assertEqual(bp.tenths([{"n": 0}], 0), [0.0])
        figure, css = bp.donut_html([], 0, "2026-12-14")
        self.assertIn("Largest: none.", figure)
        self.assertEqual(css, "")
        self.assertEqual(bp.donut_slices({"x": {"key": "x", "label": "X", "n": 0, "aliased": True}}, 0), [])

    def test_monthly_html_handles_zero_commits(self):
        out = bp.monthly_html([("2026-01", 0, 31, 31), ("2026-02", 0, 28, 28)], bp.BEFORE_AI)
        self.assertIn("Monthly commits", out)
        self.assertIn("from 0 to 0", out)
        self.assertIn("bars-bar", out)

    def test_monthly_html_uses_the_largest_step_when_commits_outgrow_every_step(self):
        # 400000 commits a month passed seven times the largest 50000 grid step,
        # which made the step search raise StopIteration instead of drawing.
        out = bp.monthly_html([("2026-01", 400000, 31, 31), ("2026-02", 420000, 28, 28)], bp.BEFORE_AI)
        self.assertIn("from 400,000 to 420,000", out)
        self.assertIn("bars-bar", out)
        self.assertEqual(out.count('class="bars-grid"'), 10)  # 0 to 450,000 in 50,000 steps

    def test_monthly_series_sums_projects_and_uses_real_month_length(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "monthly.csv"
            p.write_text("month,project,commits_landed,commits_all_refs,days\n"
                         "2026-02,a,1,2,28\n2026-02,b,1,3,28\n2026-12,a,0,1,31\n")
            self.assertEqual(bp.monthly_series(p), [("2026-02", 5, 28, 28), ("2026-12", 1, 31, 31)])

    def test_check_fails_when_the_tokens_block_is_stale(self):
        with tempfile.TemporaryDirectory() as d:
            page = pathlib.Path(d) / "page.html"
            charts = pathlib.Path(d) / "charts-data.json"
            with patch.object(bp, "CHARTS_DATA", str(charts)), patch.object(sys, "argv", [
                    "build_building_page.py", "--page", str(page), "--data", str(ROOT / "research" / "data")]):
                bp.main()
            with patch.object(sys, "argv", [
                    "build_building_page.py", "--check", "--page", str(page),
                    "--data", str(ROOT / "research" / "data")]):
                bp.main()
            stale = page.read_text(encoding="utf-8").replace("billion tokens", "billion stale", 1)
            page.write_text(stale, encoding="utf-8")
            with patch.object(sys, "argv", [
                    "build_building_page.py", "--check", "--page", str(page),
                    "--data", str(ROOT / "research" / "data")]):
                with self.assertRaises(SystemExit) as cm:
                    bp.main()
            self.assertIn("does not match", str(cm.exception))

    def test_charts_data_donut_percentages_sum_to_100(self):
        with tempfile.TemporaryDirectory() as d:
            page = pathlib.Path(d) / "page.html"
            charts = pathlib.Path(d) / "charts-data.json"
            with patch.object(bp, "CHARTS_DATA", str(charts)), patch.object(sys, "argv", [
                    "build_building_page.py", "--page", str(page), "--data", str(ROOT / "research" / "data")]):
                bp.main()
            data = json.loads(charts.read_text(encoding="utf-8"))
            pcts = [s["pct"] for s in data["donut"]]
            self.assertEqual(len(pcts), len(data["donut"]))
            self.assertAlmostEqual(sum(pcts), 100.0, places=6)

    def test_token_dates_from_data_are_escaped_in_the_page(self):
        with tempfile.TemporaryDirectory() as d:
            tok = json.loads(pathlib.Path(bp.TOKENS).read_text(encoding="utf-8"))
            tok["claude_measured"]["from"] = "<img src=x onerror=alert(2)>"
            tok_path = pathlib.Path(d) / "data.json"
            tok_path.write_text(json.dumps(tok), encoding="utf-8")
            page = pathlib.Path(d) / "page.html"
            charts = pathlib.Path(d) / "charts-data.json"
            with patch.object(bp, "TOKENS", str(tok_path)), patch.object(bp, "CHARTS_DATA", str(charts)), \
                    patch.object(sys, "argv", [
                        "build_building_page.py", "--page", str(page),
                        "--data", str(ROOT / "research" / "data")]):
                bp.main()
            out = page.read_text(encoding="utf-8")
            self.assertNotIn("<img src=x onerror=alert(2)>", out)
            self.assertIn("&lt;img src=x onerror=alert(2)&gt;", out)

    def test_named_group_marked_aliased_is_not_counted_twice(self):
        groups = {
            "eth2": {"key": "eth2", "label": "eth2-quickstart", "n": 90, "aliased": True},
            "other-public": {"key": "other-public", "label": "Other public", "n": 10, "aliased": False},
            "other-private": {"key": "other-private", "label": "Other private work", "n": 0, "aliased": False},
        }
        slices = bp.donut_slices(groups, 100)
        self.assertEqual(sum(s["n"] for s in slices), 100)
        self.assertEqual(sum(1 for s in slices if s["key"] == "eth2"), 1)

    def test_fill_replaces_one_pair_and_rejects_broken_markers(self):
        self.assertEqual(bp.fill("a<!-- gen:x -->old<!-- /gen:x -->b", "x", "NEW"),
                         "a<!-- gen:x -->NEW<!-- /gen:x -->b")
        self.assertEqual(bp.fill("a/* gen:x */old/* /gen:x */b", "x", "NEW"),
                         "a/* gen:x */NEW/* /gen:x */b")
        for text in ("a<!-- gen:x -->old", "a<!-- /gen:x -->old<!-- gen:x -->",
                     "a<!-- gen:x --><!-- gen:x --><!-- /gen:x -->"):
            with self.assertRaises(SystemExit):
                bp.fill(text, "x", "NEW")


class ExplainerCopy(unittest.TestCase):
    HTML = ('<!doctype html><html><head><title>T</title>'
            '<link rel="canonical" href="https://chimericlabs.xyz/research/sha256/">'
            '<link rel="icon" href="x">\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link href="https://fonts.googleapis.com/css2?family=X" rel="stylesheet">\n'
            '<link rel="stylesheet" href="../../assets/share.css">'
            '<script type="module" src="../../assets/share.js"></script>'
            '<meta property="og:url" content="https://chimericlabs.xyz/research/sha256/">\n'
            '</head><body><main><nav class="art-crumb" aria-label="Breadcrumb"><a href="../../research.html">R</a></nav>'
            '<article><p><a href="../sha256-search-cost/">next</a> '
            '<a href="../trading-bot-contract/">other</a> '
            '<a href="../../research.html">Research</a></p></article></main></body></html>')

    def test_build_inlines_assets_and_rewrites_links(self):
        out = bec.build(self.HTML, "https://miner.example/how.html")
        self.assertNotIn('src="../../', out)
        self.assertNotIn("fonts.googleapis", out)
        self.assertIn("<style>", out)
        self.assertIn("navigator.clipboard", out)
        self.assertIn('href="https://miner.example/how.html"', out)
        self.assertIn('href="search-complexity.html"', out)
        self.assertIn('href="https://chimericlabs.xyz/research/trading-bot-contract/"', out)
        self.assertIn('href="https://chimericlabs.xyz/research.html"', out)
        self.assertNotIn('og:url', out)
        self.assertEqual(bec.relative(bec.article(out)), bec.article(self.HTML))

    def test_keep_source_canonical_when_none(self):
        out = bec.build(self.HTML, None)
        self.assertIn('href="https://chimericlabs.xyz/research/sha256/"', out)

    def test_build_refuses_to_inline_an_asset_outside_the_site(self):
        html = self.HTML.replace('</head>', '<link rel="stylesheet" href="../../../../etc/passwd"></head>')
        with self.assertRaises(ValueError):
            bec.build(html, None)

    def test_article_and_pictures(self):
        html = '<article>A</article><figure class="pic">1</figure><figure class="pic">2</figure>'
        self.assertEqual(bec.article(html), "<article>A</article>")
        self.assertEqual(bec.pictures(html), ['<figure class="pic">1</figure>', '<figure class="pic">2</figure>'])

    def test_shared_pictures(self):
        pic = lambda key, body: f'<figure class="pic"><svg><title id="{key}">{body}</title></svg></figure>'
        self.assertEqual(bec.shared_pictures(pic("a", 1) + pic("b", 1), pic("b", 1) + pic("c", 1)), 1)
        self.assertEqual(bec.shared_pictures("", pic("a", 1)), 0)
        self.assertIsNone(bec.shared_pictures(pic("a", 1), pic("a", 2)))
        self.assertIsNone(bec.shared_pictures(pic("a", 1), pic("a", 1) * 2))


class ShareCards(unittest.TestCase):
    def _site(self, tmp):
        from PIL import Image
        root = pathlib.Path(tmp)
        (root / "assets" / "cards").mkdir(parents=True)
        img = Image.new("RGB", (400, 200), "#123456")
        for rel in ("index.html", "research/foo/index.html"):
            d = (root / rel).parent
            d.mkdir(parents=True, exist_ok=True)
            img.save(d / "poster.png")
        (root / "index.html").write_text(
            '<html><head><title>Home</title><meta property="og:image" '
            'content="https://chimericlabs.xyz/poster.png?v=abc"></head><body><main>'
            '<h2 id="film">Film</h2><video poster="poster.png" controls>'
            '<source src="film.mp4" type="video/mp4"></video></main></body></html>')
        (root / "research" / "foo" / "index.html").write_text(
            '<html><head><title>Foo</title><meta property="og:image" '
            'content="https://chimericlabs.xyz/research/foo/poster.png?v=def"></head><body><main>'
            '<h2 id="film">Film</h2><video poster="poster.png" controls>'
            '<source src="film.mp4" type="video/mp4"></video></main></body></html>')
        return root

    def test_cards_use_local_poster_even_with_site_url_and_query(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = self._site(tmp)
            with patch.object(share, "text_card", side_effect=AssertionError("should crop poster")):
                share.cards(root)
            for rel in ("assets/cards/home.jpg", "assets/cards/research-foo.jpg",
                        "watch/research-foo/film/card.jpg", "watch/film/card.jpg"):
                p = root / rel
                self.assertTrue(p.is_file(), rel)
                with Image.open(p) as im:
                    self.assertEqual(im.width, im.height * 2, rel)

    def test_local_asset_resolution(self):
        root = pathlib.Path("/site")
        p = root / "research/x/index.html"
        self.assertEqual(share.local_asset(root, p, "https://chimericlabs.xyz/assets/cards/a.jpg?v=1"),
                         root / "assets/cards/a.jpg")
        self.assertEqual(share.local_asset(root, p, "poster.png?v=2#x"), p.parent / "poster.png")
        self.assertEqual(share.local_asset(root, p, "/assets/cards/a.jpg?v=1"), root / "assets/cards/a.jpg")
        self.assertEqual(share.local_asset(root, p, "/poster.png?v=2"), root / "poster.png")
        self.assertEqual(share.local_asset(root, p, "/assets/cards/a.jpg#x"), root / "assets/cards/a.jpg")
        self.assertIsNone(share.local_asset(root, p, "https://example.com/a.jpg"))
        self.assertIsNone(share.local_asset(root, p, "../../../outside.jpg"))
        self.assertIsNone(share.local_asset(root, p, None))


class PortfolioInventory(unittest.TestCase):
    def _row(self, i, **kw):
        base = {"id": i, "name": f"r{i}", "description": None, "language": "Python", "archived": False,
                "stargazers_count": 0, "updated_at": "2026-12-01T00:00:00Z",
                "html_url": f"https://github.com/chimera-defi/r{i}", "fork": False, "size": 1}
        base.update(kw)
        return base

    def test_fetch_paginates_and_filters(self):
        page1 = [self._row(i) for i in range(96)]
        page1 += [self._row(100, fork=True), self._row(101, size=0),
                  self._row(102, id=989444924), self._row(103, archived=True)]
        page2 = [self._row(200), self._row(201)]
        with patch.object(pi.subprocess, "check_output",
                          side_effect=[json.dumps(page1).encode(), json.dumps(page2).encode()]) as call:
            repos = pi.fetch()
        self.assertEqual(call.call_count, 2)
        args = call.call_args_list[0].args[0]
        self.assertIn("page=1", args[-1])
        self.assertEqual([r["id"] for r in repos], list(range(96)) + [103, 200, 201])
        self.assertEqual(set(repos[0]), set(pi.FIELDS))

    def test_noscript_filters_archived_and_escapes(self):
        out = pi.noscript([{"html_url": "https://x/?a=1&b=2", "name": "a<b", "archived": False},
                           {"html_url": "https://x/y", "name": "old", "archived": True}])
        self.assertIn("https://x/?a=1&amp;b=2", out)
        self.assertIn("a&lt;b", out)
        self.assertNotIn("old", out)

    def _write_site(self, root, count=0):
        (root / "portfolio.html").write_text(
            '<html><body><!--inventory-list-->old<!--/inventory-list-->'
            '<script type="application/json" id="repo-snapshot">{"as_of":"old","repos":[]}</script></body></html>')
        (root / "index.html").write_text(
            f'<div class="band-ro">{count}</div>\n<div class="fl-label band-cap">Original public repos on GitHub</div>')

    def test_check_rejects_non_integer_snapshot_size(self):
        repo = {k: self._row(1)[k] for k in pi.FIELDS}
        repo["size"] = "0"
        snap = {"as_of": "2026-12-01", "repos": [repo]}
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "portfolio.html").write_text(
                '<html><body><!--inventory-list-->' + pi.noscript([repo])
                + '<!--/inventory-list--><script type="application/json" id="repo-snapshot">'
                + json.dumps(snap) + '</script></body></html>')
            (root / "index.html").write_text(
                '<div class="band-ro">1</div>\n<div class="fl-label band-cap">Original public repos on GitHub</div>')
            with in_dir(root), self.assertRaises(SystemExit) as cm:
                pi.main("--check")
            self.assertIn("size/fork", str(cm.exception))

    def test_check_rejects_mistyped_snapshot_repo_fields(self):
        bad = [("updated_at", None), ("updated_at", 20261201), ("stargazers_count", "0"),
               ("description", 5), ("language", ["x"])]
        for field, value in bad:
            with self.subTest(field=field, value=value), tempfile.TemporaryDirectory() as tmp:
                repo = {k: self._row(1)[k] for k in pi.FIELDS}
                if value is None:
                    del repo[field]
                else:
                    repo[field] = value
                snap = {"as_of": "2026-12-01", "repos": [repo]}
                root = pathlib.Path(tmp)
                (root / "portfolio.html").write_text(
                    '<html><body><!--inventory-list-->' + pi.noscript([repo])
                    + '<!--/inventory-list--><script type="application/json" id="repo-snapshot">'
                    + json.dumps(snap) + '</script></body></html>')
                (root / "index.html").write_text(
                    '<div class="band-ro">1</div>\n<div class="fl-label band-cap">Original public repos on GitHub</div>')
                with in_dir(root), self.assertRaises(SystemExit) as cm:
                    pi.main("--check")
                self.assertIn("updated_at", str(cm.exception))

    def test_main_write_check_unknown_mode_and_markers(self):
        repos = [{k: self._row(1)[k] for k in pi.FIELDS}]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._write_site(root, 0)
            with in_dir(root), patch.object(pi, "fetch", return_value=repos):
                self.assertEqual(pi.main("--write"), 0)
                self.assertEqual(pi.main("--check"), 0)
                self.assertEqual(pi.load((root / "portfolio.html").read_text())["repos"], repos)
                self.assertIn('<div class="band-ro">1</div>', (root / "index.html").read_text())
                (root / "index.html").write_text((root / "index.html").read_text().replace(">1<", ">2<"))
                self.assertEqual(pi.main("--check"), 1)
                with self.assertRaises(SystemExit):
                    pi.main("--writ")
            (root / "portfolio.html").write_text("<html>no markers</html>")
            with in_dir(root), self.assertRaises(SystemExit):
                pi.main("--check")


class WrenJobs(unittest.TestCase):
    def test_host_jobs_skips_cron_env_and_maps_names(self):
        def fake_run(cmd, **kw):
            if cmd[:2] == ["systemctl", "--user"]:
                return SimpleNamespace(stdout="- - - bus-router.timer bus-router.service\n")
            return SimpleNamespace(stdout="PATH=/usr/bin:/bin\n# comment\n"
                                   "*/5 * * * * /u/cron_script.sh\n"
                                   "0 * * * * /u/Crypto_watch.py\n"
                                   "0 * * * * /u/qmd-refresh-all.sh\n")
        with patch.object(cwj.subprocess, "run", side_effect=fake_run):
            jobs = cwj.host_jobs()
        self.assertEqual(jobs, {"bus-router", "cron_script", "crypto-cron", "qmd-refresh"})

    def test_host_jobs_crypto_word_in_arguments_does_not_hide_script(self):
        def fake_run(cmd, **kw):
            if cmd[:2] == ["systemctl", "--user"]:
                return SimpleNamespace(stdout="")
            return SimpleNamespace(stdout="0 * * * * /u/Crypto_watch.py\n"
                                   "0 * * * * /u/evil.sh crypto\n")
        with patch.object(cwj.subprocess, "run", side_effect=fake_run):
            self.assertEqual(cwj.host_jobs(), {"crypto-cron", "evil"})

    def test_host_jobs_crypto_word_without_any_script_counts_crypto_cron(self):
        def fake_run(cmd, **kw):
            if cmd[:2] == ["systemctl", "--user"]:
                return SimpleNamespace(stdout="")
            return SimpleNamespace(stdout="0 * * * * echo crypto\n"
                                   "0 1 * * * Crypto research notes\n")
        with patch.object(cwj.subprocess, "run", side_effect=fake_run):
            self.assertEqual(cwj.host_jobs(), {"crypto-cron"})

    def test_host_jobs_counts_only_the_jobs_own_script_not_arguments_or_comments(self):
        def fake_run(cmd, **kw):
            if cmd[:2] == ["systemctl", "--user"]:
                return SimpleNamespace(stdout="")
            return SimpleNamespace(stdout="0 * * * * /u/backup.sh --config /etc/foo.py\n"
                                   "0 0 * * * run_paper_track_cron.py /u/helper.sh\n"
                                   "0 1 * * * /u/a.sh # helper.py runs too\n")
        with patch.object(cwj.subprocess, "run", side_effect=fake_run):
            self.assertEqual(cwj.host_jobs(), {"backup", "paper-track", "a"})

    def test_host_jobs_records_each_chained_script_and_ignores_comments(self):
        def fake_run(cmd, **kw):
            if cmd[:2] == ["systemctl", "--user"]:
                return SimpleNamespace(stdout="")
            return SimpleNamespace(stdout="0 1 * * * /u/a.sh && /u/b.sh\n"
                                   "0 2 * * * /u/c.sh # /u/comment.py\n")
        with patch.object(cwj.subprocess, "run", side_effect=fake_run):
            self.assertEqual(cwj.host_jobs(), {"a", "b", "c"})

    def test_page_jobs_checks_counts_and_missing_crypto_defaults_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "jobs.html"
            p.write_text('<h2>Agent jobs (2)</h2><code>a</code><code>b</code>'
                         '<h2>Crypto research (1)</h2>'
                         '<h2>Bad jobs (3)</h2><code>c</code></article>')
            names, bad, crypto = cwj.page_jobs(str(p))
            self.assertEqual(names, {"a", "b", "c"})
            self.assertEqual(crypto, 1)
            self.assertEqual(len(bad), 1)
            self.assertIn("Bad jobs", bad[0])
            p.write_text('<h2>Agent jobs (1)</h2><code>a</code></article>')
            self.assertEqual(cwj.page_jobs(str(p))[2], 0)
            p.write_text('<h2>Agent jobs (1)</h2><code>a</code><h2>crypto research (1)</h2></article>')
            names, bad, crypto = cwj.page_jobs(str(p))
            self.assertEqual((names, bad, crypto), ({"a"}, [], 1))

    def test_page_jobs_refuses_non_regular_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            fifo = pathlib.Path(tmp) / "jobs.html"
            os.mkfifo(fifo)
            with patch.object(cwj, "PAGE", str(fifo)), patch.object(cwj, "host_jobs", return_value=set()):
                with self.assertRaises(SystemExit) as cm:
                    cwj.main()
                self.assertIn("non-regular", str(cm.exception))

    def test_main_matches_and_reports_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = pathlib.Path(tmp) / "jobs.html"
            page.write_text('<h2>Agent jobs (1)</h2><code>a</code><h2>Crypto research (1)</h2></article>')
            with patch.object(cwj, "PAGE", str(page)), patch.object(cwj, "host_jobs", return_value={"a", "crypto-cron"}):
                self.assertEqual(cwj.main(), 0)
            with patch.object(cwj, "PAGE", str(page)), patch.object(cwj, "host_jobs", return_value={"a", "b", "crypto-cron"}):
                self.assertEqual(cwj.main(), 1)
            page.write_text('<h2>Agent jobs (1)</h2><code>a</code></article>')
            with patch.object(cwj, "PAGE", str(page)), patch.object(cwj, "host_jobs", return_value={"a"}):
                self.assertEqual(cwj.main(), 0)


class MeshProof(unittest.TestCase):
    def test_pure_formatting_helpers(self):
        self.assertEqual(bm.day("2026-12-03"), "3 Dec 2026")
        self.assertEqual(bm.host("https://www.example.com/x"), "example.com")
        self.assertEqual(bm.basket({"price": {"in": 1.5, "out": 2}}), 3.5)
        self.assertIsNone(bm.basket({}))
        self.assertEqual([bm.price_value(x) for x in (2, 8.1, 0.228, 4.13)], ["2", "8.10", "0.228", "4.13"])
        self.assertEqual(bm.times(0.0015), "0.0015×")
        self.assertEqual(bm.usd(0.5), "0.5")
        self.assertEqual(bm.usd(1.2), "1.20")
        self.assertIn("A &amp; B", bm.link("https://example.com/?a=1&b=2", "A & B"))
        for bad in ("http://example.com", "javascript:alert(1)"):
            with self.assertRaises(ValueError):
                bm.link(bad, "x")

    def test_synced_rewrites_both_count_phrases(self):
        old_data = bm.data
        bm.data = {"projects": [{"kind": "router"}, {"kind": "router"}, {"kind": "provider"}]}
        try:
            self.assertEqual(bm.synced("track 71 inference routers and 54 inference providers"),
                             "track 2 inference routers and 1 inference providers")
            self.assertEqual(bm.synced("a table of 9 inference routers"), "a table of 2 inference routers")
        finally:
            bm.data = old_data

    def test_equal_offer_is_not_counted_as_cheaper(self):
        self.assertEqual(bm.below([1, 2], [1, 2]), 0.0)
        data = copy.deepcopy(bm.data)
        data["prices"][0]["offerUSD"] = list(data["prices"][0]["listUSD"])
        with patch.object(bm, "data", data):
            out = "".join(bm.block_price_lede())
        self.assertIn(f"cheaper on {len(data['prices']) + len(data['crossovers']) - 1} of", out)
        self.assertNotIn("by 0% to", out)

    def test_generated_blocks_escape_dataset_values(self):
        data = copy.deepcopy(bm.data)
        payload = '<img src=x onerror=alert(1)>'
        data["mesh"]["batchSize"] = payload
        data["prices"][0]["offers"] = payload
        data["prices"][0]["sellers"] = payload
        s = data["settlements"]
        ss = s["superSeeder"]
        for key in ("topThreePct", "sellers", "buyers", "thresholdPct", "loyalPct", "topThreeBuyersPct"):
            s[key] = payload
        for key in ("buyers", "days", "dashboardBuyers", "statedPct", "yieldPct"):
            ss[key] = payload
        ss["priceMultiple"] = [payload, payload]
        real = bm.table
        tries = real("dispatchbench_attempts.csv")
        tries[0]["passed"] = payload
        with patch.object(bm, "data", data), patch.object(bm, "table", lambda n: copy.deepcopy(tries) if n == "dispatchbench_attempts.csv" else real(n)):
            out = "".join(bm.block_gas()) + "".join(bm.block_matched()) + "".join(bm.block_paid()) + "".join(bm.block_speed()) + "".join(bm.block_tests())
        self.assertNotIn("<img", out)
        self.assertIn("&lt;img", out)

    def _copy_mesh_repo(self, root):
        root = pathlib.Path(root)
        for rel in ("scripts/build_meshproof.py", "scripts/share.py", "scripts/safe_write.py",
                    "scripts/check_orphans.py", "research/meshproof/data.json",
                    "research/meshproof/checklist.json", "research/meshproof/index.html",
                    "research/routers/index.html", "research.html", "index.html", "llms.txt",
                    "research/data/prices.csv", "research/inference-prices/index.html", "research/data/subscription_runs.csv", "research/data/dispatchbench_attempts.csv", "research/data/swarm_daily.csv", "research/data/swarm_failures.csv", "research/data/swarm_speed.csv",
                    "research/wren/index.html", "research/lane-bench/index.html", "research/lane-bench/lane_bench.tsv",
                    "research/claudefolio/index.html", "research/token-usage/daily.csv",
                    "scripts/swarm_window.py"):
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dst)
        return root

    def test_check_and_build_sync_every_page_from_mutated_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy_mesh_repo(tmp)
            data_path = root / "research/meshproof/data.json"
            data = json.loads(data_path.read_text())
            data["matched"]["label"] = "Qwen Test (qwen/qwen-test)"
            data["prices"].append(copy.deepcopy(data["prices"][0]))
            data_path.write_text(json.dumps(data))
            script = str(root / "scripts/build_meshproof.py")
            check = subprocess.run([sys.executable, script, "--check"], capture_output=True, text=True)
            self.assertNotEqual(check.returncode, 0)
            build = subprocess.run([sys.executable, script], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            recheck = subprocess.run([sys.executable, script, "--check"], capture_output=True, text=True)
            self.assertEqual(recheck.returncode, 0, recheck.stderr)
            for rel in ("research/routers/index.html", "research.html", "llms.txt", "index.html"):
                text = (root / rel).read_text()
                self.assertIn("prices for Qwen Test and 13 models on the Surplus market", text)
            self.assertNotIn("Kimi K3.1 Pro and eight models", (root / "index.html").read_text())

    def test_prose_counts_and_unit_price_follow_dataset(self):
        data = copy.deepcopy(bm.data)
        data["classes"].append({"name": "Extra", "text": "Another kind of seller with text."})
        real = bm.table
        files = {
            "subscription_runs.csv": [{"plan": "P", "monthly_cad": "52", "model": "g/gemini-4-neon", "effort": "medium", "date": "2026-11-25",
                                       "calls": "1", "input_tokens": "500000", "output_tokens": "500000",
                                       "weekly_pct_before": str(pct), "weekly_pct_after": "0", "source": "s"} for pct in (10, 20, 30)],
            "dispatchbench_attempts.csv": real("dispatchbench_attempts.csv") + real("dispatchbench_attempts.csv")[:1],
        }
        with patch.object(bm, "data", data), patch.object(bm, "table", lambda n: copy.deepcopy(files.get(n)) or real(n)):
            kinds = "".join(bm.block_kinds())
            sub = "".join(bm.block_subscription())
            speed = "".join(bm.block_speed())
            nav = bm.synced('<li><a href="#kinds">Five kinds of seller</a></li>')
        self.assertIn("Six kinds of seller", kinds)
        self.assertIn("Six kinds of seller", nav)
        self.assertIn("Three Gemini 4 runs", sub)
        self.assertIn("about CA$2.40 per 1M", sub)
        self.assertIn("All four models", speed)

    def test_synced_escapes_matched_model_label(self):
        data = copy.deepcopy(bm.data)
        data["matched"]["label"] = '<img src=x onerror=alert(1)> (x/y)'
        with patch.object(bm, "data", data):
            out = bm.synced("prices for Kimi K3.1 Pro and eight models on the Surplus market")
        self.assertNotIn("<img", out)
        self.assertIn("&lt;img", out)

    def test_build_replaces_markers_and_rejects_missing(self):
        out = bm.build("x<!-- generated:a -->\nold\n<!-- /generated:a -->y",
                       {"a": lambda: ["new1", "new2"]})
        self.assertEqual(out, "x<!-- generated:a -->\nnew1\nnew2\n<!-- /generated:a -->y")
        with self.assertRaises(SystemExit):
            bm.build("nothing here", {"a": lambda: ["x"]})

    def _mini_repo(self, root, page_text):
        repo = pathlib.Path(root)
        mesh = repo / "research" / "meshproof"
        mesh.mkdir(parents=True)
        (mesh / "index.html").write_text(page_text)
        checklist = {
            "names": ["R"], "keys": ["checked", "projects", "tracked", "mesh", "copyFeatures", "copyIdeas"],
            "renamed": {}, "retired": {"names": {}, "keys": {}}, "fields": {},
            "lengths": {"projects": 1},
            "pages": {"research/meshproof/index.html": {"sections": [], "figures": 0, "images": 0}},
        }
        (mesh / "checklist.json").write_text(json.dumps(checklist))
        data = {
            "checked": "2026-12-14",
            "projects": [{"name": "R", "kind": "router", "sources": ["https://example.com"],
                          "checked": "2026-12-14", "crypto": False, "group": "g", "token": "",
                          "fee": "flat", "benefit": "benefit text long enough", "price": None}],
            "tracked": [], "mesh": {"feePct": 1, "gas": {"escrow": [1, 2], "sequential": [3, 4], "random": [5, 6]}},
            "copyFeatures": [], "copyIdeas": [],
        }
        return repo, mesh, data

    def test_check_checklist_flags_uppercase_img_without_src(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, mesh, data = self._mini_repo(tmp, "<p><b>1%</b><img src=\"/x.jpg\"><IMG></p>")
            with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", repo), \
                    patch.object(bm, "page", mesh / "index.html"), patch.object(bm, "data", data):
                gone = bm.check_checklist()
            self.assertTrue(any("without a src" in g for g in gone), gone)

    def test_check_checklist_counts_uppercase_img_for_image_minimum(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, mesh, data = self._mini_repo(tmp, '<p><b>1%</b><IMG SRC="/x.jpg"></p>')
            checklist = json.loads((mesh / "checklist.json").read_text())
            checklist["pages"]["research/meshproof/index.html"]["images"] = 1
            (mesh / "checklist.json").write_text(json.dumps(checklist))
            with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", repo), \
                    patch.object(bm, "page", mesh / "index.html"), patch.object(bm, "data", data):
                gone = bm.check_checklist()
            self.assertFalse(any("fewer than 1 images" in g for g in gone), gone)
            self.assertFalse(any("without a src" in g for g in gone), gone)

    def test_check_checklist_reads_img_src_attributes_not_other_attribute_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, mesh, data = self._mini_repo(
                tmp, '<p><b>1%</b><img alt="see src=/x.jpg"><FIGURE src="/x.jpg"></FIGURE></p>')
            (repo / "x.jpg").write_text("x")
            checklist = json.loads((mesh / "checklist.json").read_text())
            checklist["pages"]["research/meshproof/index.html"]["figures"] = 1
            (mesh / "checklist.json").write_text(json.dumps(checklist))
            with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", repo), \
                    patch.object(bm, "page", mesh / "index.html"), patch.object(bm, "data", data):
                gone = bm.check_checklist()
            self.assertTrue(any("without a src" in g for g in gone), gone)
            self.assertFalse(any("missing image" in g for g in gone), gone)
            self.assertFalse(any("fewer than 1 figures" in g for g in gone), gone)

    def test_check_checklist_reports_missing_fee_pct_through_a_symlinked_repo_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = pathlib.Path(tmp) / "real"
            real.mkdir()
            repo, mesh, data = self._mini_repo(real, "<p>no fee pct here</p>")
            link = pathlib.Path(tmp) / "linkrepo"
            link.symlink_to(real, target_is_directory=True)
            with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", link), \
                    patch.object(bm, "page", link / "research" / "meshproof" / "index.html"), patch.object(bm, "data", data):
                gone = bm.check_checklist()
            self.assertTrue(any("missing mesh.feePct" in g for g in gone), gone)

    def test_check_checklist_refuses_a_page_outside_the_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, mesh, data = self._mini_repo(tmp, "<p><b>1%</b></p>")
            outside = pathlib.Path(tmp).parent / (pathlib.Path(tmp).name + "-secret.html")
            outside.write_text("SECRET", encoding="utf-8")
            try:
                checklist = json.loads((mesh / "checklist.json").read_text())
                checklist["pages"] = {f"../{outside.name}": {"sections": [], "figures": 0, "images": 0}}
                (mesh / "checklist.json").write_text(json.dumps(checklist))
                with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", repo), \
                        patch.object(bm, "page", mesh / "index.html"), patch.object(bm, "data", data):
                    gone = bm.check_checklist()
            finally:
                outside.unlink(missing_ok=True)
            self.assertTrue(any("outside the repo" in g for g in gone), gone)

    def test_check_checklist_flags_source_urls_missing_from_the_routers_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, mesh, data = self._mini_repo(tmp, "<p><b>1%</b></p>")
            routers = repo / "research" / "routers" / "index.html"
            routers.parent.mkdir(parents=True)
            data["matched"] = {"source": "https://example.com/a"}
            data["settlements"] = {"source": "https://example.com/b"}
            data["traffic"] = {"source": "https://example.com/c"}
            routers.write_text("https://example.com/a https://example.com/b https://example.com/c")
            with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", repo), \
                    patch.object(bm, "page", mesh / "index.html"), patch.object(bm, "data", data):
                gone = bm.check_checklist()
                self.assertFalse(any("not linked" in g for g in gone), gone)
                data["traffic"]["source"] = "https://example.com/new"
                gone = bm.check_checklist()
            self.assertTrue(any("traffic.source" in g and "not linked" in g for g in gone), gone)

    def test_check_checklist_rejects_bad_price_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, mesh, data = self._mini_repo(tmp, "<p><b>1%</b></p>")
            data["projects"][0]["price"] = {"in": 1, "out": 2, "date": "2026-12-15",
                                            "time": "25:99", "src": "https://example.com",
                                            "currency": "USD"}
            with patch.object(bm, "ROOT", mesh), patch.object(bm, "repo", repo), \
                    patch.object(bm, "page", mesh / "index.html"), patch.object(bm, "data", data):
                gone = bm.check_checklist()
            self.assertTrue(any("price needs" in g for g in gone), gone)


class FilmKitPage(unittest.TestCase):
    def test_fill_and_seconds(self):
        self.assertEqual(bf.fill("a<!-- gen:x -->old<!-- /gen:x -->b", "x", "NEW"),
                         "a<!-- gen:x -->NEW<!-- /gen:x -->b")
        with self.assertRaises(SystemExit):
            bf.fill("a<!-- gen:x -->old", "x", "NEW")
        self.assertEqual([bf.seconds(1.0), bf.seconds(1.25), bf.seconds(90.0), bf.seconds(12.34)],
                         ["1 s", "1.2 s", "90 s", "12.3 s"])

    def test_card_and_build(self):
        film = {"id": "f1", "title": "Film", "mp4": "f1.mp4", "poster": "f1.jpg", "w": 10, "h": 20,
                "seconds": 4.0, "aspect": "1:2", "line": "A line.", "note": "Note",
                "link": ["https://example.com", "Code"], "credits": "Someone."}
        card = bf.card(film)
        self.assertIn('class="film tall"', card)
        self.assertIn("Note <a href=\"https://example.com\">Code</a>.", card)
        self.assertIn("4 s", card)
        page = ('<head><meta name="description" content="old"></head><body>'
                '<!-- gen:toc -->x<!-- /gen:toc -->'
                '<!-- gen:count -->x<!-- /gen:count -->'
                '<!-- gen:films -->x<!-- /gen:films --></body>')
        out = bf.build(page, {"description": "new desc", "films": [film]})
        self.assertIn("One", out)
        self.assertIn("new desc", out)
        self.assertIn('<h2 id="f1">Film</h2>', out)
        self.assertIn('href="#f1"', out)
        more = [dict(film, id=f"f{i}") for i in range(13)]
        self.assertIn("13", bf.build(page, {"description": "d", "films": more}))

    def test_game_link_survives_on_the_film_page_only_for_a_local_demo(self):
        film = {"id": "pitch", "title": "Pitch", "mp4": "pitch.mp4", "poster": "pitch.jpg",
                "w": 1280, "h": 1280, "aspect": "1:1", "seconds": 30, "line": "The pitch.",
                "link": ["https://chimericlabs.xyz/demos/breach/", "Play BREACH & fly"]}

        def render(**options):
            card = bf.card(dict(film, **options))
            video, = share.videos(card)
            info = {"src": "<head></head>" + card, "desc": "Story", "title": "Films"}
            return share.watch_page(ROOT, ROOT / "research/filmkit/index.html", info, video)[1]

        link = '<a href="https://chimericlabs.xyz/demos/breach/">Play BREACH &amp; fly</a>'
        self.assertNotIn(link, render())
        page = render(watch_link=True)
        self.assertIn(link, page)
        self.assertIn('<p class="figcap">The pitch.</p>', page)
        self.assertIn('playsinline', page)
        self.assertIn('href="../../../research/filmkit/#pitch"', page)
        breach = "https://chimericlabs.xyz/demos/breach/"
        self.assertIn(link.replace('breach/', 'breach/?src=filmkit'),
                      render(watch_link=True, link=[breach + "?src=filmkit", "Play BREACH & fly"]))
        self.assertIn("breach%2F%3Fsrc%3Dx", share.tweet_url(breach, "Play"))
        self.assertNotIn("src%3Dx", share.tweet_url(breach + "other/", "Other"))
        for url in (breach + "?src=filmkit&name=123", breach + "?src=x", "https://example.com/demos/breach/", "https://chimericlabs.xyz/demos/../",
                    "https://chimericlabs.xyz/external/", "//example.com/", "javascript:alert(1)"):
            self.assertNotIn("Play outside", render(watch_link=True, link=[url, "Play outside"]))

    def test_card_escapes_plain_fields_and_rejects_unsafe_links(self):
        film = {"id": 'f" onmouseover="alert(0)', "title": "<img src=x onerror=alert(1)>",
                "mp4": 'f.mp4"><script>alert(2)</script>', "poster": 'p.jpg" onerror="alert(3)',
                "w": 10, "h": 20, "seconds": 4.0, "aspect": "<i>1:2</i>", "kicker": "<b>kick</b>",
                "line": "<em>trusted line</em>", "credits": '<a href="https://example.com">credits</a>',
                "link": ["javascript:alert(4)", "<b>unsafe label</b>"]}
        out = bf.card(film)
        for payload in ("<img", 'onmouseover="', "<script>", 'onerror="', "javascript:", "<b>unsafe label</b>", "<i>", "<b>kick</b>"):
            self.assertNotIn(payload, out)
        self.assertIn("<em>trusted line</em>", out)

    def test_build_escapes_the_description_attribute(self):
        page = ('<head><meta name="description" content="old"></head><body>'
                '<!-- gen:toc -->x<!-- /gen:toc --><!-- gen:count -->x<!-- /gen:count -->'
                '<!-- gen:films -->x<!-- /gen:films --></body>')
        out = bf.build(page, {"description": '"><img src=x onerror=alert(1)>', "films": []})
        self.assertNotIn("<img", out)
        self.assertIn("&quot;&gt;&lt;img", out)

    def test_safe_href_rejects_backslash_and_control_chars(self):
        for bad in ("https:\\evil.com", "java\\script:alert(1)", "a\x01b", "a\x7fb", "good.com\\@evil.com"):
            self.assertEqual(bf.safe_href(bad), "", bad)
        for good in ("https://example.com/x", "/ok/path", "../ok", "#frag", "?q=1", "HTTPS://EX.COM/X"):
            self.assertEqual(bf.safe_href(good), good, good)


if __name__ == "__main__":
    unittest.main()
