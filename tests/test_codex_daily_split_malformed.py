"""Regression tests for codex_daily_split malformed JSON. Run: python3 -m unittest tests.test_codex_daily_split_malformed"""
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


class CodexSplitMalformedLines(unittest.TestCase):
    def test_non_dict_json_and_payloads_are_skipped(self):
        mod = load_module("codex_split_under_test", "scripts/token-usage/codex_daily_split.py", ["codex_daily_split.py"])
        lines = [
            "[]\n",
            '"session"\n',
            '{"type": "session_meta", "payload": ["not", "a", "dict"]}\n',
            '{"timestamp": "2026-10-19T00:00:00Z", "payload": {"type": "token_count", "info": []}}\n',
            json.dumps({"timestamp": "2026-10-19T00:00:00Z", "type": "session_meta", "payload": {"id": "s1"}}) + "\n",
            json.dumps({"timestamp": "2026-10-19T23:30:00-05:00", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3,
                                      "reasoning_output_tokens": 1, "total_tokens": 16}}}}) + "\n",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "session.jsonl"
            path.write_text("".join(lines))
            sid, fork, ev = mod.parse(str(path))
        self.assertEqual((sid, fork), ("session", ""))
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0][0], "2026-10-19")
        self.assertEqual(ev[0][2:7], (10, 2, 3, 1, 16))


if __name__ == "__main__":
    unittest.main()
