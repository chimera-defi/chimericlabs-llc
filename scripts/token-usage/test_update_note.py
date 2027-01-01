#!/usr/bin/env python3
"""update_note.py after a UTC rollover: daily.csv runs to today, data.json still ends yesterday. Run: python3 -I scripts/token-usage/test_update_note.py"""
import csv, json, os, re, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ["date", "commits_landed", "tokens_total", "tokens_claude", "claude_token_status"]

def row(d, c=1): return {"date": d, "commits_landed": str(c), "tokens_total": "5", "tokens_claude": "5", "claude_token_status": "measured"}

def run(csv_dates, json_dates, weekly=None, env=None, changelog=None):
    with tempfile.TemporaryDirectory() as t:
        P = lambda n: os.path.join(t, n)
        data = lambda ds: {"data_through": ds[-1] + " 09:00:00 UTC", "daily": [row(d) for d in ds]}
        for n in ("old.json", "new.json"):
            with open(P(n), "w") as f: json.dump(data(json_dates), f)
        with open(P("d.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, COLS, extrasaction="ignore"); w.writeheader(); w.writerows(row(d) for d in csv_dates)
        open(P("w.csv"), "w").write(weekly or "date,week_reset,percent_used,sampled_at\n2026-11-26,2026-11-30T00:00:00+00:00,50,\n")
        open(P("c.csv"), "w").write(changelog or "date,section,text\n")
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "update_note.py"), P("old.json"), P("new.json"), P("d.csv"), P("w.csv"), P("o.json"), P("c.csv")], capture_output=True, text=True, env=env)
        if p.returncode == 0:
            with open(P("o.json")) as f: p.note = json.load(f)
        return p

class T(unittest.TestCase):
    def test_equal(self): self.assertEqual(run(["2026-11-25", "2026-11-26"], ["2026-11-25", "2026-11-26"]).returncode, 0)
    def test_oversized_field_fails_cleanly(self):
        p = run(["2026-11-25", "2026-11-26"], ["2026-11-25", "2026-11-26"], "date,week_reset,percent_used,sampled_at\n" + "x" * 200000)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("update_note:", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
    def test_rollover_extra_days(self): self.assertEqual(run(["2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28"], ["2026-11-25", "2026-11-26"]).returncode, 0)
    def test_mismatch_still_fails(self): self.assertNotEqual(run(["2026-11-24", "2026-11-26"], ["2026-11-25", "2026-11-26"]).returncode, 0)
    def test_missing_days_fail(self): self.assertNotEqual(run(["2026-11-25"], ["2026-11-25", "2026-11-26"]).returncode, 0)
    def test_naive_sampled_at_is_read_as_utc(self):
        weekly = "date,week_reset,percent_used,sampled_at\n2026-11-26,2026-11-30T00:00:00+00:00,50,2026-11-26 15:00:00\n"
        p = run(["2026-11-25", "2026-11-26"], ["2026-11-25", "2026-11-26"], weekly, dict(os.environ, TZ="America/New_York"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Weekly limit: 50% used. Read 2026-11-26 15:00:00 UTC.", p.note["sections"]["changes"])

    def test_changelog_drops_after_ten_days(self):
        log = "date,section,text\n2026-11-16,gaps,Old event.\n2026-11-17,gaps,Recent event.\n"
        p = run(["2026-11-25", "2026-11-26"], ["2026-11-25", "2026-11-26"], changelog=log)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("Old event.", p.note["sections"]["gaps"])
        self.assertIn("Recent event.", p.note["sections"]["gaps"])

    def test_recovered_split_around_first_measured_day(self):
        recovered = lambda d, v: dict(row(d), tokens_claude=str(v), claude_token_status="recovered")
        with tempfile.TemporaryDirectory() as t:
            P = lambda n: os.path.join(t, n)
            rows = [recovered("2026-06-09", 700000000), recovered("2026-09-11", 300000000)]
            for n in ("old.json", "new.json"):
                with open(P(n), "w") as f: json.dump({"data_through": "2026-09-11 09:00:00 UTC", "daily": rows, "claude_measured": {"from": "2026-07-10"}}, f)
            with open(P("d.csv"), "w", newline="") as f:
                w = csv.DictWriter(f, COLS); w.writeheader(); w.writerows(rows)
            with open(P("w.csv"), "w") as f: f.write("date,week_reset,percent_used,sampled_at\n2026-09-11,2026-09-14T00:00:00+00:00,50,\n")
            with open(P("c.csv"), "w") as f: f.write("date,section,text\n")
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "update_note.py"), P("old.json"), P("new.json"), P("d.csv"), P("w.csv"), P("o.json"), P("c.csv")], check=True, capture_output=True)
            with open(P("o.json")) as f: note = json.load(f)
        self.assertIn("That total includes 1.0B Claude tokens from days when all Claude records were recovered. Of that part, 0.7B came before 10 Jul. The other 0.3B came from that day on.", note["sections"]["gaps"])
        for line in sum(note["sections"].values(), []):   # the page check refuses a sentence over 15 words or 2 numbers, and only the nightly refresh runs it
            for sentence in line.replace(". ", ".\n").splitlines():
                self.assertLessEqual(len(sentence.split()), 15, sentence)
                self.assertLessEqual(len(re.findall(r"\d(?:[\d,.:-]*\d)?", sentence)), 2, sentence)

if __name__ == "__main__": unittest.main()
