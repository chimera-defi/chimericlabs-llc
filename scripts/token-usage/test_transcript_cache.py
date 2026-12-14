"""Regression cases for incremental transcript scans."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import fable_callers as fable

ADVISOR = Path(__file__).resolve().parents[1] / "data/advisor_scan.py"


class TranscriptCache(unittest.TestCase):
    def test_named_sessions_reuse_counts(self):
        with tempfile.TemporaryDirectory() as root, patch.object(fable, "TR", root):
            project = Path(root) / "demo-fable"
            project.mkdir()
            path = project / "session.jsonl"
            path.touch()
            with patch.object(fable, "scan_file", side_effect=AssertionError("reread")):
                counts = fable.named_fable_models(["claude-demo-fable"], {str(path): {"sonnet-5-5": 3}})
            self.assertEqual(counts, {"sonnet-5-5": 3})

    def test_advisor_cutoff_and_first_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / ".claude/projects/demo"
            project.mkdir(parents=True)
            out = root / "advisor.csv"
            env = dict(os.environ, HOME=tmp)
            for name, tokens in [("a", 3), ("b", 9)]:
                usage = {"iterations": [{"type": "advisor_message", "input_tokens": tokens}]}
                record = {"timestamp": "2026-07-02", "message": {"id": "m", "usage": usage}}
                (project / (name + ".jsonl")).write_text(json.dumps(record) + "\n")

            def read(since):
                subprocess.run([sys.executable, "-I", ADVISOR, out, since], env=env,
                               check=True, stdout=subprocess.DEVNULL)
                with out.open() as stream:
                    return [row["input"] for row in csv.DictReader(stream)]

            self.assertEqual(read("2026-07-03"), [])
            self.assertEqual(read("2026-07-02"), ["3"])
            (project / "a.jsonl").write_text("")
            self.assertEqual(read("2026-07-02"), ["9"])


if __name__ == "__main__":
    unittest.main()
