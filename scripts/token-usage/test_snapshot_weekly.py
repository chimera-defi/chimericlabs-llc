#!/usr/bin/env python3
"""Offline regression tests for weekly CLI output."""
import datetime as dt
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import snapshot_weekly as weekly


class WeeklyUsage(unittest.TestCase):
    now = dt.datetime(2026, 12, 12, 12, tzinfo=dt.timezone.utc)
    old = "Current week (all models): 91% used · resets Dec 12, 4pm (Europe/Berlin)"
    new = "Current week (all models): 91% used · day 7 of 7 · resets Dec 12, 4pm (Europe/Berlin)"

    def read(self, output):
        with patch.object(weekly.subprocess, "run") as run:
            run.return_value.stdout = output
            return weekly.read_usage(self.now)

    def test_old_and_new_formats(self):
        for line in (self.old, self.new):
            with self.subTest(line=line):
                result = self.read(line + "\nCurrent week (Fable): 12% used · day 2 of 7 · resets Dec 12, 4pm (Europe/Berlin)")
                self.assertEqual((result["percent_used"], result["fable_percent"], result["week_reset"]),
                                 ("91", "12", "2026-12-12T16:00:00+01:00"))

    def test_reset_in_the_next_year(self):
        for day in ("Jan 2, 2027, 4pm", "Jan 2, 4pm"):   # the CLI adds the year when the reset is not in this one
            with self.subTest(day=day):
                result = self.read(self.new.replace("Dec 12, 4pm", day) + "\n" + self.new.replace("all models", "Fable").replace("Dec 12, 4pm", day))
                self.assertEqual((result["percent_used"], result["fable_percent"], result["week_reset"]),
                                 ("91", "91", "2027-01-02T16:00:00+01:00"))

    def test_missing_or_malformed_all_models_fails_closed(self):
        for line in ("", self.new.replace("all models", "Fable"),
                     self.new.replace("day 7 of 7", "day 8 of 7"),
                     self.new.replace("day 7 of 7", "day 7 of 8"),
                     self.new.replace("91% used", "91% remaining")):
            with self.subTest(line=line), self.assertRaises(SystemExit):
                self.read(line)

    def test_unreadable_reset_fails_closed_with_a_message(self):
        for bad in ("Dex 12, 4pm (Europe/Berlin)", "Dec 32, 4pm (Europe/Berlin)", "Dec 12, 4:75pm (Europe/Berlin)",
                    "Dec 12, 4pm (Europe/Nowhere)", "Dec 12, 4pm (/etc)"):
            with self.subTest(bad=bad), self.assertRaisesRegex(SystemExit, "^snapshot_weekly: "):
                self.read(self.new.replace("Dec 12, 4pm (Europe/Berlin)", bad))

    def test_extra_columns_fail_closed_with_a_message(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "weekly.csv"
            path.write_text("date,extra\n2026-12-12,x\n")
            with self.assertRaisesRegex(SystemExit, "^snapshot_weekly: "):
                weekly.load(path)

    def test_sync_keeps_columns_the_state_row_leaves_empty(self):
        import csv as _csv, tempfile
        today = dt.datetime.now(dt.timezone.utc).date().isoformat()
        cols = "date,week_reset,percent_used,fable_percent,split_claude_code,split_chats,split_cowork,split_other,sampled_at"
        with tempfile.TemporaryDirectory() as d:
            csvp, stp = Path(d) / "weekly.csv", Path(d) / "state.csv"
            csvp.write_text(cols + "\r\n" + ",".join([today, "2027-01-02T16:00:00+01:00", "50", "5", "", "7", "", "", "2027-01-01T00:00:00+00:00"]) + "\r\n")
            stp.write_text(cols + "\r\n" + ",".join([today, "2027-01-02T16:00:00+01:00", "99", "12", "", "", "", "", "2027-01-01T10:00:00+00:00"]) + "\r\n")
            with patch.object(sys, "argv", ["snapshot_weekly.py", "--csv", str(csvp), "--sync-from", str(stp)]):
                weekly.main()
            with csvp.open(newline="") as fh:
                rows = list(_csv.DictReader(fh))
        self.assertEqual((rows[-1]["percent_used"], rows[-1]["split_chats"], rows[-1]["sampled_at"]),
                         ("99", "7", "2027-01-01T10:00:00+00:00"))


if __name__ == "__main__":
    unittest.main()
