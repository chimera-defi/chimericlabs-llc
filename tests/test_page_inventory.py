#!/usr/bin/env python3
"""The page inventory gate: a heading or block that leaves a research page is a finding unless moved.

Runs scripts/check_page_inventory.py against throwaway git repos so the test does
not depend on the real history. Run: python3 -m pytest tests/test_page_inventory.py
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_page_inventory.py"

BASE = '<html><body><h2 id="a">Commits by project since October 2025, merged or not</h2>' \
       '<figure class="donut-wrap"><svg role="img"></svg></figure>' \
       '<h2 id="b">Method</h2></body></html>'


def run(repo, base, head):
    return subprocess.run(
        [sys.executable, str(SCRIPT), base, head, "--repo", repo],
        capture_output=True, text=True,
    )


class LiveLosses(unittest.TestCase):
    PAGE = ('<h2>Speed against the median</h2><svg><rect/><rect/><rect/><rect/></svg><svg></svg>'
            '<div class="speed-bar"></div><img src="a.png">')

    def test_a_chart_an_emptied_svg_and_a_missing_page_are_losses(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from check_page_inventory import losses, measure
        old = measure(self.PAGE)
        self.assertEqual(losses(old, measure(self.PAGE)), [])
        self.assertEqual(losses(old, measure(self.PAGE.replace("<svg></svg>", ""))), ["svg 2 -> 1"])
        self.assertEqual(losses(old, measure(self.PAGE.replace("<rect/>", ""))), ["marks 4 -> 0"])
        self.assertEqual(losses(old, measure(self.PAGE.replace('class="speed-bar"', ""))), ["bars 1 -> 0"])
        self.assertEqual(losses(old, None), ["page gone"])


    def test_live_keeps_the_peak_waits_for_a_second_run_and_accepts_by_path(self):
        import json
        from unittest import mock
        sys.path.insert(0, str(ROOT / "scripts"))
        import check_page_inventory as c
        rows = lambda n: "<table>" + "<tr></tr>" * n + "</table>"
        site, sent = {"sitemap.xml": "<loc>https://s/p</loc>"}, []
        with tempfile.TemporaryDirectory() as tmp:
            base = tmp + "/b.json"

            def go(n, *extra):
                site["p"] = rows(n)
                with mock.patch.object(c, "fetch", lambda u: site[u[len("https://s/"):]]), \
                     mock.patch.object(c.subprocess, "run", lambda cmd, **kw: sent.append(cmd) or mock.Mock(returncode=0)), \
                     self.assertRaises(SystemExit) as end:
                    c.live(["https://s/", "--baseline", base, "--notify", "x", *extra])
                return end.exception.code

            self.assertEqual([go(20), go(17), go(14)], [0, 0, 1])  # two small drops add up
            self.assertEqual(sent, [])
            self.assertEqual([go(14), go(13), len(sent)], [1, 1, 1])  # told once, on the second run
            self.assertEqual(go(13, "--accept", "/p"), 0)
            with open(base) as f:
                self.assertEqual(json.load(f)["pages"]["p"]["tr"], 13)


class PageInventory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True).stdout

    def commit(self, html, message="edit"):
        page = Path(self.repo) / "research" / "x" / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(html)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def test_a_new_page_has_nothing_to_lose(self):
        base = self.commit(BASE)
        page = Path(self.repo) / "research" / "y" / "index.html"
        page.parent.mkdir()
        page.write_text("<html><body><h2>New</h2></body></html>")
        out = run(self.repo, base, self.commit(BASE + "<!-- edit -->"))
        self.assertEqual(out.stdout.strip(), "0 finding(s) across 1 changed page(s)")
        self.assertEqual(out.returncode, 0)

    def test_a_revision_that_does_not_resolve_fails_the_gate(self):
        base = self.commit(BASE)
        for pair in ((base, "nope"), ("", base)):
            with self.subTest(pair=pair):
                out = run(self.repo, *pair)
                self.assertEqual(out.returncode, 1)
                self.assertIn("not a commit", out.stderr)

    def test_a_heading_that_leaves_the_page_is_a_finding(self):
        base = self.commit(BASE)
        head = self.commit("<html><body><h2>Method</h2></body></html>")
        out = run(self.repo, base, head)
        self.assertIn("commits by project since october # merged or not", out.stdout)
        self.assertIn("LOST BLOCK", out.stdout)
        self.assertEqual(out.returncode, 1)

    def test_a_reworded_or_renumbered_heading_is_not_a_finding(self):
        base = self.commit(BASE)
        head = self.commit('<html><body><h2>Commits by project since October 2026</h2>'
                           '<figure class="donut-wrap"><svg role="img"></svg></figure>'
                           '<h2>Method</h2></body></html>')
        out = run(self.repo, base, head)
        self.assertEqual(out.stdout.strip(), "0 finding(s) across 1 changed page(s)")
        self.assertEqual(out.returncode, 0)

    def test_a_removes_line_waives_the_finding(self):
        base = self.commit(BASE)
        head = self.commit("<html><body><h2>Method</h2></body></html>", "drop the donut\n\nremoves: commits by project")
        out = run(self.repo, base, head)
        self.assertNotIn("commits by project", out.stdout)
        self.assertIn("LOST BLOCK", out.stdout)  # a heading waiver does not cover the chart
        head = self.commit("<html><body><h2>Method</h2> </body></html>", "again\n\nremoves: figure\nremoves: svg")
        out = run(self.repo, base, head)
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_a_removes_line_on_an_earlier_commit_of_the_range_counts(self):
        base = self.commit(BASE)
        self.commit("<html><body><h2>Method</h2></body></html>", "drop\n\nremoves: commits by project\nremoves: figure\nremoves: svg")
        self.git("commit", "-q", "--allow-empty", "-m", "Merge the branch")
        out = run(self.repo, base, self.git("rev-parse", "HEAD").strip())
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_a_heading_moved_behind_a_named_link_is_not_a_finding(self):
        base = self.commit(BASE)
        head = self.commit('<html><body><a href="data.html">Commits by project since October 2025, merged or not</a>'
                           '<figure class="donut-wrap"><svg role="img"></svg></figure><h2>Method</h2></body></html>')
        out = run(self.repo, base, head)
        self.assertNotIn("commits by project", out.stdout)
        self.assertEqual(out.returncode, 0)

    def test_a_page_that_is_gone_loses_everything_unless_waived(self):
        base = self.commit(BASE)
        page = Path(self.repo) / "research" / "x" / "index.html"
        page.unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "drop the page")
        out = run(self.repo, base, self.git("rev-parse", "HEAD").strip())
        self.assertIn("LOST TITLE", out.stdout)
        self.assertIn("LOST BLOCK", out.stdout)
        self.assertEqual(out.returncode, 1)
        page.write_text("<html><body><h2>Method</h2></body></html>")
        base2 = self.commit(BASE)
        page.unlink()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "drop it\n\nremoves: research/x")
        out = run(self.repo, base2, self.git("rev-parse", "HEAD").strip())
        self.assertEqual(out.stdout.strip(), "0 finding(s) across 1 changed page(s)")
        self.assertEqual(out.returncode, 0)


class RedirectConfinement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/same":
                    self.send_response(302)
                    self.send_header("Location", "/ok")
                elif self.path == "/off":
                    self.send_response(302)
                    self.send_header("Location", "https://example.com/off")
                else:
                    body = b"<html><body>ok</body></html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.end_headers()

            def log_message(self, *args):
                pass

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_fetch_follows_same_host_and_refuses_off_site(self):
        import urllib.error
        sys.path.insert(0, str(ROOT / "scripts"))
        import check_page_inventory as c
        self.assertIn("ok", c.fetch(self.url + "/same"))
        refused = c.fetch(self.url + "/off")
        self.assertIsInstance(refused, urllib.error.HTTPError)
        self.assertEqual(refused.code, 302)

    def test_drawn_refuses_off_site_before_running_chrome(self):
        from unittest import mock
        sys.path.insert(0, str(ROOT / "scripts"))
        import check_page_inventory as c
        with mock.patch.object(c.subprocess, "run") as run:
            out = c.drawn(self.url + "/off")
        self.assertIsInstance(out, OSError)
        self.assertIn("redirects off site", str(out))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
