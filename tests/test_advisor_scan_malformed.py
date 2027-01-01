"""Regression tests for advisor_scan malformed JSON. Run: python3 -m unittest tests.test_advisor_scan_malformed"""
import importlib.util
import json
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


class AdvisorScanMalformedLines(unittest.TestCase):
    def test_non_dict_json_and_iterations_are_skipped(self):
        mod = load_module("advisor_scan_under_test", "scripts/data/advisor_scan.py", ["advisor_scan.py", "/tmp/unused.csv"])
        lines = [
            '["advisor_message"]\n',
            '"advisor_message"\n',
            '{"message": "advisor_message", "timestamp": "2026-07-02"}\n',
            '{"message": {"id": "m", "usage": {"iterations": ["advisor_message"]}}, "timestamp": "2026-07-02"}\n',
            json.dumps({"timestamp": "2026-07-02T03:00:00Z", "message": {"id": "ok", "usage": {"iterations": [
                {"type": "advisor_message", "input_tokens": 7, "model": "claude-fable"}]}}}) + "\n",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "a.jsonl"
            path.write_text("".join(lines))
            got = mod.scan(str(path))
        self.assertEqual([(row[1], row[3]) for row in got], [("2026-07-02", 7)])


if __name__ == "__main__":
    unittest.main()
