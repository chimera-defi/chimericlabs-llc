"""Regression test for games/build.py refusing a non-regular index.html input. Run: python3 -m unittest tests/test_games_build.py"""
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


class GamesBuildNonRegularOutput(unittest.TestCase):
    def test_fifo_index_html_is_refused_instead_of_blocking(self):
        d = tempfile.TemporaryDirectory()
        try:
            root = pathlib.Path(d.name)
            (root / "games").mkdir()
            (root / "scripts").mkdir()
            build = root / "games" / "build.py"
            shutil.copyfile(pathlib.Path(__file__).resolve().parents[1] / "games" / "build.py", build)
            shutil.copyfile(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "safe_write.py",
                            root / "scripts" / "safe_write.py")
            (root / "research.html").write_text(
                '<html><head><title>R</title><meta name="description" content="d">'
                '<script type="application/ld+json">{}</script></head>'
                '<body><nav></nav><main><p>x</p></main><footer>f</footer></body></html>')
            spec = importlib.util.spec_from_file_location("games_build_under_test", build)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for href in module.HREF.values():
                target = root / "games" / href
                if href.endswith("/"):
                    target.mkdir(parents=True, exist_ok=True)
                    (target / "index.html").write_text("x")
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("x")
            os.mkfifo(root / "games" / "index.html")
            result = subprocess.run([sys.executable, str(build)], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 1)
            self.assertIn("refusing non-regular output", result.stderr)
        finally:
            d.cleanup()


if __name__ == "__main__":
    unittest.main()
