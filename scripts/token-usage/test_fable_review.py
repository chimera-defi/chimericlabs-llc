#!/usr/bin/env python3
"""Regression test for fable_review.sh. Run: python3 -I scripts/token-usage/test_fable_review.py"""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent / "fable_review.sh"


class FableReview(unittest.TestCase):
    def test_large_output_is_truncated_and_posted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            home = root / "home"
            repo = home / "workspace/chimericlabs-data-refresh-src"
            gen = home / "claude-usage-audit/dashboard-v5-20261031"
            (repo / "scripts/token-usage").mkdir(parents=True)
            gen.mkdir(parents=True)
            (repo / "scripts/token-usage/refresh.sh").write_text("#!/usr/bin/env bash\necho refresh\n")
            (gen / "check_v5.py").write_text("print('check')\n")
            (home / ".config/crss").mkdir(parents=True)
            bus = root / "bus"
            (bus / "bin").mkdir(parents=True)
            posted = root / "posted.jsonl"
            (bus / "bin/coordination_bus_cli.py").write_text(
                "import json, sys\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n" % str(posted))
            bin_dir = root / "bin"
            bin_dir.mkdir()
            claude = bin_dir / "claude"
            claude.write_text("#!/usr/bin/env bash\ncat >/dev/null\npython3 -c 'print((\"x\" * 599 + \"\\n\") * 200, end=\"\")'\n")
            claude.chmod(0o755)
            script = root / "fable_review.sh"
            text = SCRIPT.read_text()
            marker = "BUS=/home/agents/agent-host-chat-control"
            self.assertIn(marker, text)
            script.write_text(text.replace(marker, "BUS=%s" % bus))
            script.chmod(0o755)
            env = dict(os.environ, HOME=str(home), PATH="%s:%s" % (bin_dir, os.environ["PATH"]))
            proc = subprocess.run([str(script), "reviewer"], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            argv = json.loads(posted.read_text().splitlines()[-1])
            summary = argv[argv.index("--summary") + 1]
            prefix = "Weekly Fable review, token-usage: "
            self.assertTrue(summary.startswith(prefix))
            self.assertEqual(len(summary.removeprefix(prefix)), 3500)
            self.assertEqual(len(proc.stdout.rstrip("\n")), 3500)
            self.assertIn("weekly reviewer (Fable)", (home / ".config/crss/fable-ledger.md").read_text())

    def test_symlinked_input_is_refused_and_not_sent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            home = root / "home"
            repo = home / "workspace/chimericlabs-data-refresh-src"
            gen = home / "claude-usage-audit/dashboard-v5-20261031"
            (repo / "scripts/token-usage").mkdir(parents=True)
            gen.mkdir(parents=True)
            (repo / "scripts/token-usage/refresh.sh").write_text("#!/usr/bin/env bash\necho refresh\n")
            secret = home / "private.txt"
            secret.write_text("TOPSECRET_TOKEN_12345\n")
            (gen / "check_v5.py").symlink_to(secret)
            (home / ".config/crss").mkdir(parents=True)
            bus = root / "bus"
            (bus / "bin").mkdir(parents=True)
            posted = root / "posted.jsonl"
            (bus / "bin/coordination_bus_cli.py").write_text(
                "import json, sys\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n" % str(posted))
            bin_dir = root / "bin"
            bin_dir.mkdir()
            captured = root / "claude-stdin.txt"
            claude = bin_dir / "claude"
            claude.write_text("#!/usr/bin/env bash\ncat > %s\necho findings-ok\n" % captured)
            claude.chmod(0o755)
            script = root / "fable_review.sh"
            text = SCRIPT.read_text()
            marker = "BUS=/home/agents/agent-host-chat-control"
            self.assertIn(marker, text)
            script.write_text(text.replace(marker, "BUS=%s" % bus))
            script.chmod(0o755)
            env = dict(os.environ, HOME=str(home), PATH="%s:%s" % (bin_dir, os.environ["PATH"]))
            proc = subprocess.run([str(script), "reviewer"], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("refusing symlinked or non-regular input", proc.stdout)
            self.assertFalse(captured.exists())
            self.assertNotIn("TOPSECRET_TOKEN_12345", posted.read_text())
            self.assertFalse((home / ".config/crss/fable-ledger.md").exists())

    def test_bad_recipient_is_refused_before_claude_or_bus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            home = root / "home"
            (home / ".config/crss").mkdir(parents=True)
            bus = root / "bus"
            (bus / "bin").mkdir(parents=True)
            posted = root / "posted.jsonl"
            (bus / "bin/coordination_bus_cli.py").write_text(
                "import json, sys\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n" % str(posted))
            bin_dir = root / "bin"
            bin_dir.mkdir()
            claude = bin_dir / "claude"
            claude.write_text("#!/usr/bin/env bash\ntouch %s\n" % (root / "called"))
            claude.chmod(0o755)
            script = root / "fable_review.sh"
            text = SCRIPT.read_text()
            marker = "BUS=/home/agents/agent-host-chat-control"
            self.assertIn(marker, text)
            script.write_text(text.replace(marker, "BUS=%s" % bus))
            script.chmod(0o755)
            env = dict(os.environ, HOME=str(home), PATH="%s:%s" % (bin_dir, os.environ["PATH"]))
            for bad in ("-x", "evil*recipient --sender other", "a b"):
                proc = subprocess.run([str(script), bad], env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                self.assertIn("refusing recipient", proc.stderr)
            self.assertFalse((root / "called").exists())
            self.assertFalse(posted.exists())


if __name__ == "__main__":
    unittest.main()
