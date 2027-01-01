"""Regression tests for events empty codex rows. Run: python3 -m unittest tests.test_events_empty"""
import csv
import importlib.util
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_module(name, rel, argv):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "argv", argv):
        spec.loader.exec_module(module)
    return module


class EventsWithoutCodexRows(unittest.TestCase):
    def test_missing_codex_rows_keep_claude_and_handwritten_events(self):
        mod = load_module("events_under_test", "scripts/data/events.py", ["events.py", "/tmp/unused"])
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            hand = root / "hand"
            hand.mkdir()
            (hand / "claude_daily_dim.csv").write_text(
                "date,model,input,output\n2026-07-01,claude-opus-5-5,1000000,500000\n")
            (hand / "codex_session_files.csv").write_text("model,first_ts,last_ts\n")
            out = root / "events.csv"
            out.write_text("date,label,kind,source\n2026-06-01,Manual note,policy,https://example.test/note\n")
            with mock.patch.object(mod, "OUT", out), mock.patch.object(mod.sys, "argv", ["events.py", str(hand)]):
                mod._run()
            with out.open() as fh:
                rows = list(csv.DictReader(fh))
        labels = {row["label"] for row in rows}
        self.assertIn("Manual note", labels)
        self.assertIn("Opus 5.5 first appears", labels)

    def test_codex_row_without_last_timestamp_is_ignored(self):
        mod = load_module("events_under_test2", "scripts/data/events.py", ["events.py", "/tmp/unused"])
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            hand = root / "hand"
            hand.mkdir()
            (hand / "claude_daily_dim.csv").write_text("date,model,input,output\n")
            (hand / "codex_session_files.csv").write_text(
                "model,first_ts,last_ts\n" + "\n".join("gpt-6,2026-07-01T00:00:00Z," for _ in range(200)) + "\n")
            out = root / "events.csv"
            with mock.patch.object(mod, "OUT", out), mock.patch.object(mod.sys, "argv", ["events.py", str(hand)]):
                mod._run()
            with out.open() as fh:
                rows = list(csv.DictReader(fh))
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
