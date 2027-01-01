#!/usr/bin/env python3
"""Regression test for post_receipt.sh. Run: python3 -I scripts/token-usage/test_post_receipt.py"""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent / "post_receipt.sh"


class PostReceipt(unittest.TestCase):
    def test_regular_bus_cli_posts_and_hardlinked_cli_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            bus = root / "bus"
            (bus / "bin").mkdir(parents=True)
            posted = root / "posted.jsonl"
            cli = ("import json, sys\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n" % str(posted))
            (bus / "bin/coordination_bus_cli.py").write_text(cli)

            bin_dir = root / "bin"
            bin_dir.mkdir()
            systemctl = bin_dir / "systemctl"
            systemctl.write_text(
                "#!/usr/bin/env bash\n"
                "case \"$*\" in\n"
                "  *ActiveState*) echo inactive ;;\n"
                "  *InvocationID*) echo abc123 ;;\n"
                "  *Result*) echo success ;;\n"
                "  *ExecMainStartTimestamp*) echo 'Thu 2027-01-01 01:30:00 UTC' ;;\n"
                "esac\n"
            )
            systemctl.chmod(0o755)
            journalctl = bin_dir / "journalctl"
            journalctl.write_text("#!/usr/bin/env bash\nexit 0\n")
            journalctl.chmod(0o755)

            script = root / "post_receipt.sh"
            text = SCRIPT.read_text()
            marker = "BUS=/home/agents/agent-host-chat-control"
            self.assertIn(marker, text)
            script.write_text(text.replace(marker, "BUS=%s" % bus))
            script.chmod(0o755)
            env = dict(os.environ, PATH="%s:%s" % (bin_dir, os.environ["PATH"]))

            proc = subprocess.run([str(script), "claude-launcher"], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(len(posted.read_text().splitlines()), 1)

            source = root / "attacker_cli.py"
            source.write_text(cli)
            (bus / "bin/coordination_bus_cli.py").unlink()
            os.link(source, bus / "bin/coordination_bus_cli.py")

            proc = subprocess.run([str(script), "claude-launcher"], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("refusing", proc.stderr)
            self.assertEqual(len(posted.read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
