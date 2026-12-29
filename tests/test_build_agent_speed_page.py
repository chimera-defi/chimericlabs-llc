import pathlib
import re
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import build_agent_speed_page as page  # noqa: E402


class RebuildKeepsHeadAndBar(unittest.TestCase):
    def test_share_meta_seo_and_bar_survive_a_rebuild(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            speed = root / "research" / "agent-swarm-speed"
            speed.mkdir(parents=True)
            out = speed / "index.html"
            old = ('<head>\n<!-- share:meta -->\n<meta property="og:title" content="T">\n<!-- /share:meta -->\n'
                   '<script type="application/ld+json" id="seo-ld">{"@type":"Article"}</script>\n</head>\n<body>\n'
                   '<main>\nx\n<!-- share:bar --><div class="share">S</div><!-- /share:bar -->\n</main>\n</body>')
            out.write_text(old)
            fresh = '<head>\n<meta charset="utf-8">\n</head>\n<body>\n<main>\ny\n</main>\n</body>'
            with mock.patch.object(page, "ROOT", root), mock.patch.object(page, "DIR", speed), \
                    mock.patch.object(page, "build", return_value=fresh), \
                    mock.patch.object(sys, "argv", ["build_agent_speed_page.py"]):
                page.main()
            written = out.read_text()
            self.assertIn('<!-- share:meta -->', written)
            self.assertIn('id="seo-ld"', written)
            self.assertIn('<!-- share:bar -->', written)
            self.assertLess(written.index("<!-- share:bar -->"), written.index("</main>"))


class OutsideRootRefused(unittest.TestCase):
    def test_dir_outside_root_is_refused_not_written(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            evil = pathlib.Path(d).parent / (pathlib.Path(d).name + "-evil")
            evil.mkdir()
            try:
                out = evil / "index.html"
                out.write_text("ORIGINAL")
                with mock.patch.object(page, "ROOT", root), mock.patch.object(page, "DIR", evil), \
                        mock.patch.object(page, "build", return_value="NEW"), \
                        mock.patch.object(sys, "argv", ["build_agent_speed_page.py"]):
                    with self.assertRaises(SystemExit) as cm:
                        page.main()
                self.assertIn("outside the repo", str(cm.exception))
                self.assertEqual(out.read_text(), "ORIGINAL")
            finally:
                import shutil
                shutil.rmtree(evil, ignore_errors=True)


class ScatterBounds(unittest.TestCase):
    def test_points_below_the_axis_minimum_stay_inside_the_plot(self):
        eight = {"goose": {"wall": (-50, 0, 0), "cost": (-50, 0, 0), "ok": 1, "n": 1}}
        figure = page.chart(eight)
        points = [(float(cx), float(cy)) for cx, cy in re.findall(r'<circle cx="([^"]+)" cy="([^"]+)"', figure)]
        self.assertTrue(points)
        for cx, cy in points:
            self.assertGreaterEqual(cx, 56)
            self.assertLessEqual(cx, 348)
            self.assertGreaterEqual(cy, 12)
            self.assertLessEqual(cy, 312)


if __name__ == "__main__":
    unittest.main()
