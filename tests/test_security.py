"""Security regression tests for site scripts. Run: python3 -m unittest tests/test_security.py"""
import base64
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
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


if __name__ == "__main__":
    unittest.main()
