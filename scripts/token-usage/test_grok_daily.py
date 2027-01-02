#!/usr/bin/env python3
"""Tests for grok_daily.py, the append-only Grok token ledger. Run: python3 -m pytest -q scripts/token-usage/test_grok_daily.py"""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "grok_daily.py")
HEADER = ["date", "requests", "prompt_tokens", "cached_prompt_subset", "completion_tokens"]


def event(ts, prompt, cached, completion, msg="shell.turn.inference_done", **extra):
    ctx = dict(prompt_tokens=prompt, cached_prompt_tokens=cached, completion_tokens=completion,
               reasoning_tokens=7, loop_index=3, model="grok-4.7", seconds=1.5)
    ctx.update(extra)
    return {"msg": msg, "ts": ts, "ctx": ctx, "session": "s1"}


class GrokDaily(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.t.name, "unified.jsonl")
        self.csv = os.path.join(self.t.name, "grok_requests_daily.csv")

    def tearDown(self):
        self.t.cleanup()

    def run_log(self, events):
        with open(self.log, "w", encoding="utf-8") as fh:
            for e in events:
                fh.write(e if isinstance(e, str) else json.dumps(e))
                fh.write("\n")
        p = subprocess.run([sys.executable, "-I", SCRIPT, self.log, self.csv],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(self.csv, newline="") as fh:
            return list(csv.reader(fh))

    def test_sums_utc_days_and_keeps_counts_only(self):
        rows = self.run_log([
            event("2026-11-16T23:30:00-05:00", 100, 40, 10),
            event("2026-11-17T01:00:00Z", 200, 80, 20),
            event("2026-11-18T12:00:00+00:00", 50, 10, 5),
            event("2026-11-18T13:00:00Z", 1, 0, 2, msg="shell.turn.start"),
            "{not json",
            "",
        ])
        self.assertEqual(rows[0], HEADER)
        self.assertEqual(rows[1:], [
            ["2026-11-17", "2", "300", "120", "30"],
            ["2026-11-18", "1", "50", "10", "5"],
        ])
        text = ""
        with open(self.csv) as fh:
            text = fh.read()
        self.assertNotIn("grok-4.7", text)
        self.assertNotIn("s1", text)
        self.assertNotIn("loop_index", text)

    def test_timestamp_that_overflows_utc_is_skipped_like_other_bad_timestamps(self):
        rows = self.run_log([
            event("9999-12-31T23:00:00-02:00", 10, 2, 3),
            event("0001-01-01T00:00:00+02:00", 10, 2, 3),
            event("2026-11-17T01:00:00Z", 10, 2, 3),
        ])
        self.assertEqual(rows[1:], [["2026-11-17", "1", "10", "2", "3"]])

    def test_rerun_does_not_double_count(self):
        events = [event("2026-11-17T01:00:00Z", 10, 2, 3)]
        first = self.run_log(events)
        second = self.run_log(events)
        self.assertEqual(first, second)
        self.assertEqual(second[1], ["2026-11-17", "1", "10", "2", "3"])

    def test_a_recorded_day_grows_when_the_current_log_has_more_events(self):
        self.run_log([event("2026-11-17T01:00:00Z", 10, 2, 3)])
        rows = self.run_log([event("2026-11-17T01:00:00Z", 10, 2, 3),
                             event("2026-11-17T02:00:00Z", 5, 1, 4)])
        self.assertEqual(rows[1:], [["2026-11-17", "2", "15", "3", "7"]])

    def test_rotated_shorter_log_does_not_lower_a_recorded_day(self):
        self.run_log([event("2026-11-17T01:00:00Z", 100, 40, 10),
                      event("2026-11-18T01:00:00Z", 20, 5, 4)])
        rows = self.run_log([event("2026-11-18T01:00:00Z", 1, 0, 1),
                             event("2026-11-19T01:00:00Z", 5, 1, 2)])
        self.assertEqual(rows[1:], [
            ["2026-11-17", "1", "100", "40", "10"],
            ["2026-11-18", "1", "20", "5", "4"],
            ["2026-11-19", "1", "5", "1", "2"],
        ])

    def test_malformed_ledger_date_is_rejected_without_rewriting(self):
        bad = "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\nnot-a-date,1,10,1,1\n"
        with open(self.csv, "w", encoding="utf-8") as fh:
            fh.write(bad)
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(event("2026-11-17T01:00:00Z", 10, 2, 3)) + "\n")
        p = subprocess.run([sys.executable, "-I", SCRIPT, self.log, self.csv],
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("YYYY-MM-DD", p.stderr)
        with open(self.csv, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), bad)

    def test_negative_or_malformed_ledger_count_is_rejected_without_rewriting(self):
        bad = "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\n2026-11-17,-3,-100,-40,-10\n"
        with open(self.csv, "w", encoding="utf-8") as fh:
            fh.write(bad)
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(event("2026-11-17T01:00:00Z", 10, 2, 3)) + "\n")
        p = subprocess.run([sys.executable, "-I", SCRIPT, self.log, self.csv],
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("non-negative integer", p.stderr)
        with open(self.csv, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), bad)


if __name__ == "__main__":
    unittest.main()
