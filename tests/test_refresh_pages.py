#!/usr/bin/env python3
"""Behavioural tests for scripts/refresh_pages.sh path checks."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "refresh_pages.sh"


class RefreshPages(unittest.TestCase):
    def test_refuses_symlinked_checkout_before_running_land_sh(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = pathlib.Path(d)
            home, target, remote = tmp / "home", tmp / "evil", tmp / "remote.git"
            (home / "workspace").mkdir(parents=True)
            (target / "scripts/token-usage").mkdir(parents=True)
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
            git = ["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@x"]
            subprocess.run(git[:3] + ["init", "-q", "-b", "main"], check=True)
            marker = tmp / "ran"
            (target / "scripts/token-usage/land.sh").write_text(
                f'#!/usr/bin/env bash\necho ran > {marker}\n')
            (target / "scripts/page_dates.py").write_text("import sys\nsys.exit(0)\n")
            subprocess.run(git + ["add", "-A"], check=True)
            subprocess.run(git + ["commit", "-qm", "init"], check=True)
            subprocess.run(git + ["remote", "add", "origin", str(remote)], check=True)
            subprocess.run(git + ["push", "-q", "-u", "origin", "main"], check=True)
            (home / "workspace/chimericlabs-data-refresh-src").symlink_to(target, target_is_directory=True)
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(tmp))
            p = subprocess.run(["bash", str(SCRIPT), "tokens"], env=env,
                               capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse(marker.exists(), "symlinked checkout ran before refusal")
            self.assertIn("refusing symlinked path", p.stderr)


if __name__ == "__main__":
    unittest.main()
