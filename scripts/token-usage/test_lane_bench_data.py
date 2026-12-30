#!/usr/bin/env python3
"""Tests for lane_bench_data.py on a small fixture with the real telemetry.db columns.

Run: python3 -I -m unittest scripts/token-usage/test_lane_bench_data.py
"""
import datetime as dt
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lane_bench_data as lbd  # noqa: E402

UNTIL = dt.datetime(2026, 12, 22, 8, 0)
START = UNTIL - dt.timedelta(hours=48)
SCHEMA = """
CREATE TABLE jobs (id TEXT PRIMARY KEY, lane TEXT, brief_type TEXT, brief_id TEXT, started TEXT, dur_s REAL,
  wait_s REAL, tps REAL, cost_usd REAL, landed INTEGER DEFAULT 0, success INTEGER, ok INTEGER, model_key TEXT, effort TEXT,
  fast INTEGER, boost INTEGER, tok_in_fresh INTEGER, tok_cache_read INTEGER, tok_output INTEGER, model_res TEXT, model_req TEXT);
CREATE TABLE lane_hist (lane TEXT, ts TEXT, plan_usd REAL, plan_period TEXT, PRIMARY KEY (lane, ts));
CREATE TABLE meter (ts TEXT, lane TEXT, window TEXT, used_frac REAL, PRIMARY KEY (ts, lane, window));
"""


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%MZ")


class LaneBench(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "telemetry.db"
        patch = mock.patch.object(lbd, "READINGS", self.dir / "plan_readings.txt")  # not the real readings
        patch.start()
        self.addCleanup(patch.stop)
        self.con = sqlite3.connect(self.db)
        self.con.execute("PRAGMA synchronous=OFF")
        self.con.executescript(SCHEMA)
        self.n = 0
        # fireworks: a plan at 8 USD/month for the whole window (2/30 month = 0.5333 USD)
        self.con.execute("INSERT INTO lane_hist VALUES ('fireworks', ?, 8.0, 'month')", (stamp(START - dt.timedelta(days=1)),))
        # deepseek: pay as you go, 12 jobs, 10 with a cost of 1 cent each
        for i in range(12):
            self.job("deepseek", "build" if i < 6 else "review", success=1 if i < 9 else 0, landed=1 if i < 3 else 0,
                     cost=0.01 if i < 10 else None, hour=i)
        for i in range(12):
            self.job("fireworks", "build" if i < 6 else "review", success=1, landed=1 if i < 3 else 0,
                     hour=i, tok=(1000, 2000, 300))
        for i in range(10):
            self.job("free", "scan", success=1, hour=i)
        self.con.commit()

    def job(self, lane, btype, success, landed=0, hour=0, cost=None, tok=None, model="m", effort="high", fast=None, boost=None):
        self.n += 1
        t = START + dt.timedelta(hours=hour, minutes=5)
        tin, tcache, tout = tok or (None, None, None)
        self.con.execute("INSERT INTO jobs (id, lane, brief_type, brief_id, started, dur_s, wait_s, tps, cost_usd,"
                         " landed, success, ok, model_key, effort, fast, boost, tok_in_fresh, tok_cache_read, tok_output)"
                         " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            f"j{self.n}", lane, btype, f"{lane}-b{hour // 2}", stamp(t), 600.0, 30.0, 50.0 + hour,
            cost, landed, success, success, model, effort, fast, boost, tin, tcache, tout))
        self.con.commit()

    def run_main(self, *extra, out=None):
        out = out or self.dir / "out.json"
        return lbd.main(["--db", str(self.db), "--out", str(out), "--now", stamp(UNTIL), *extra])

    def test_costs_follow_reference(self):
        out = self.dir / "out.json"
        self.assertEqual(self.run_main(out=out), 0)
        rows = {r["provider"]: r for r in json.loads(out.read_text())["rows"]}
        fw = rows["Fireworks"]
        self.assertEqual(fw["kind"], "plan")
        self.assertAlmostEqual(fw["cents_per_good_job"], round(100 * 8 * 2 / 30 / 12, 3), places=3)
        self.assertEqual(fw["build_lands"], 2)  # 3 landed jobs are 2 build briefs (b0, b1)
        dz = rows["DeepSeek paid (Zen)"]
        self.assertEqual(dz["kind"], "pay as you go")
        self.assertEqual(dz["cents_per_good_job"], round(10 / 9, 3))  # 10 priced good jobs cost 10c
        self.assertIsNone(rows.get("Hamster"))
        self.assertEqual(rows["OpenCode Free"]["cents_per_good_job"], 0.0)

    def test_savant_subq_cost_is_blank_not_zero(self):
        for i in range(10):
            self.job("subq", "build", success=1, landed=1, hour=i, cost=0.01)
        out, priv = self.dir / "out.json", self.dir / "private.json"
        self.assertEqual(self.run_main("--private", str(priv), out=out), 0)
        rows = {r["provider"]: r for r in json.loads(out.read_text())["rows"]}
        g = rows["Savant + SubQ"]
        self.assertEqual(g["kind"], "pay as you go")
        self.assertIsNone(g["cents_per_good_job"])
        self.assertIsNone(g["cents_per_landed_build"])
        prov = {p["name"]: p for p in json.loads(priv.read_text())["providers"]}
        self.assertIsNone(prov["Savant + SubQ"]["cost_usd"])

    def rows_and_notes(self):
        out = self.dir / "out.json"
        self.assertEqual(self.run_main(out=out), 0)
        data = json.loads(out.read_text())
        return {r["provider"]: r for r in data["rows"]}, " ".join(data["notes"])

    def judged_builds(self):  # 12 landed builds each, so both paid lanes are judged and compete on cost
        for hour in range(24, 48, 2):
            self.job("fireworks", "build", success=1, landed=1, hour=hour)
            self.job("deepseek", "build", success=1, landed=1, hour=hour, cost=0.10)

    def meter(self, window, *readings):
        self.con.executemany("INSERT INTO meter VALUES (?, 'fireworks', ?, ?)",
                             [(stamp(START + dt.timedelta(hours=h)), window, frac) for h, frac in readings])
        self.con.commit()

    def test_plan_that_ran_out_pays_for_the_share_used(self):
        # 0.1 at -10 h and 0.3 at +10 h: 0.2 at the start, so 80% of the month was used here, not 2/30
        self.meter("monthly", (-10, 0.1), (10, 0.3), (15, 0.0), (20, 0.7), (30, 1.0), (40, 1.0))  # one glitch reading
        rows, notes = self.rows_and_notes()
        self.assertEqual(rows["Fireworks"]["cost_basis"], "used")
        self.assertAlmostEqual(rows["Fireworks"]["cents_per_good_job"], 100 * 8 * 0.8 / 12, places=2)
        self.assertIn("Charged for the allowance used: Fireworks.", notes)
        self.assertNotIn("Even spread:", notes)

    def test_running_out_changes_the_lowest_cost(self):
        self.judged_builds()
        self.assertTrue(self.rows_and_notes()[0]["Fireworks"]["about_lowest"])
        self.meter("pass", (-1, 0.0), (0, 0.0), (30, 1.0))
        rows, _ = self.rows_and_notes()
        self.assertFalse(rows["Fireworks"]["about_lowest"])
        self.assertTrue(rows["DeepSeek paid (Zen)"]["about_lowest"])

    def test_plan_still_running_pays_for_the_share_its_meter_shows(self):
        # 0.5 at +40 h and 0.7 at +56 h: 0.6 at the window end
        self.meter("monthly", (0, 0.0), (40, 0.5), (56, 0.7))
        fw = self.rows_and_notes()[0]["Fireworks"]
        self.assertEqual((fw["cost_basis"], fw["cents_per_good_job"]), ("used", round(100 * 8 * 0.6 / 12, 3)))

    def test_readings_that_stop_early_give_a_floor_that_cannot_win(self):
        self.judged_builds()
        (self.dir / "plan_readings.txt").write_text(
            f"# note\nfireworks weekly=0 at={stamp(START).replace('T', ' ')}\n"
            f"fireworks weekly=55 at={stamp(START + dt.timedelta(hours=36)).replace('T', ' ')}\n")
        rows, notes = self.rows_and_notes()
        fw = rows["Fireworks"]
        self.assertEqual((fw["cost_basis"], fw["about_lowest"]), ("floor", False))
        self.assertAlmostEqual(fw["cents_per_landed_build"], 100 * 8 * 7 / 30 * 0.55 / fw["build_lands"], places=2)
        self.assertAlmostEqual(fw["cents_per_landed_build_max"], 100 * 8 * 7 / 30 / fw["build_lands"], places=2)
        self.assertTrue(rows["DeepSeek paid (Zen)"]["about_lowest"])
        self.assertIn("At least: Fireworks.", notes)

    def test_hourly_go_log_is_read_without_a_year(self):
        (self.dir / "QUOTA_LOG.tsv").write_text("12-22 01:00Z\t2\t10\t43\t1.0\n12-24 01:05Z\t0\t98\t86\t1.3\nbad line\n")
        got = lbd.plan_readings(self.dir / "none", self.dir / "QUOTA_LOG.tsv", dt.datetime(2027, 1, 2))
        self.assertEqual(got[("godeepseek", "monthly")], [(dt.datetime(2026, 12, 22, 1), 0.43), (dt.datetime(2026, 12, 24, 1, 5), 0.86)])

    def test_costs_within_chance_of_the_lowest_are_about_equal(self):
        rows = [{"provider": p, "cents_per_landed_build": c, "build_lands": n} for p, c, n in
                (("A", 3.5, 21), ("B", 4.6, 71), ("C", 17.0, 101))]
        self.assertEqual([r["provider"] for r in lbd.about_lowest(rows)], ["A", "B"])
        self.assertEqual(lbd.about_lowest([]), [])

    def test_zero_cost_is_lowest_without_log_of_zero(self):
        rows = [{"provider": p, "cents_per_landed_build": c, "build_lands": n} for p, c, n in
                (("A", 0.0, 21), ("B", 4.6, 71), ("C", 0.0, 5))]
        self.assertEqual([r["provider"] for r in lbd.about_lowest(rows)], ["A", "C"])

    def test_plan_without_a_run_out_is_named_as_even_spread(self):
        self.meter("monthly", (0, 0.10), (47, 0.12))
        rows, notes = self.rows_and_notes()
        self.assertEqual(rows["Fireworks"]["cost_basis"], "even")
        self.assertIn("Even spread: Fireworks.", notes)

    def test_plan_empty_before_the_window_never_costs_less_than_the_even_spread(self):
        self.meter("monthly", (-20, 1.0), (5, 1.0), (40, 1.0))
        fw = self.rows_and_notes()[0]["Fireworks"]
        self.assertEqual((fw["cost_basis"], fw["cents_per_good_job"]), ("even", round(100 * 8 * 2 / 30 / 12, 3)))

    def test_weekly_run_out_from_the_meter_notes_is_split_by_tokens(self):
        for hour in (-30, -20, -10, -5):  # 4 of the week's 16 equal jobs ran before the window
            self.job("fireworks", "review", success=1, hour=hour, tok=(1000, 2000, 300))
        reset, read = START + dt.timedelta(days=5), stamp(UNTIL).replace("T", " ")
        (self.dir / "METERS.md").write_text(f"# note\nfireworks 5h=0 weekly=100.01 reset_weekly={stamp(reset)} at={read}\n")
        fw = self.rows_and_notes()[0]["Fireworks"]
        self.assertEqual(fw["cost_basis"], "used")
        self.assertAlmostEqual(fw["cents_per_good_job"], 100 * 8 * 7 / 30 * 12 / 16 / 12, places=2)

    def test_a_week_that_is_half_the_month_costs_half_the_monthly_price(self):
        self.con.execute("INSERT INTO lane_hist VALUES ('commandcode', ?, 10.0, 'month')", (stamp(START),))
        for hour in range(10):
            self.job("commandcode", "review", success=1, hour=hour, tok=(1000, 2000, 300))
        at = stamp(UNTIL).replace("T", " ")
        (self.dir / "METERS.md").write_text(f"commandcode weekly=100 reset_weekly={stamp(START + dt.timedelta(days=5))} at={at}\n")
        rows, notes = self.rows_and_notes()
        self.assertEqual((rows["Command Code"]["cost_basis"], rows["Command Code"]["cents_per_good_job"]), ("used", 50.0))
        self.assertIn("except for Command Code, where a week's limit is half the month's.", notes)

    def test_meter_note_counts_only_when_it_overlaps_the_window(self):
        for read, basis in ((START - dt.timedelta(days=1), "even"), (UNTIL, "floor")):
            at = stamp(read).replace("T", " ")
            (self.dir / "METERS.md").write_text(f"fireworks weekly=98 reset_weekly={stamp(read + dt.timedelta(days=2))} at={at}\n")
            self.assertEqual(self.rows_and_notes()[0]["Fireworks"]["cost_basis"], basis)

    def test_public_file_has_only_public_keys(self):
        out = self.dir / "out.json"
        self.run_main(out=out)
        data = json.loads(out.read_text())
        self.assertEqual(list(data), ["window", "as_of", "start", "end", "notes", "rows", "speeds"])
        self.assertEqual(data["end"], "2026-12-22T08:00Z")
        keys = set().union(*(r.keys() for r in data["rows"]))
        self.assertEqual(keys, set(lbd.PUBLIC_ROW_KEYS))
        text = json.dumps(data["rows"]).lower()
        for word in ("api_key", "secret", "monthly_usd", "quota", "session_text", "prompt", "price"):
            self.assertNotIn(word, text, word)

    def test_settings_row_keeps_model_effort_and_speed_public(self):
        for i in range(6):
            self.job("deepseek", "build" if i < 3 else "review", success=1, hour=40 + i,
                     model="zen-fast", effort="low", fast=1, cost=0.01)
        for i in range(3):
            self.job("deepseek", "review", success=1, hour=44 + i, model="zen-slow", effort="high")
        for i in range(10):  # no model, effort or speed recorded at all
            self.job("hamster", "scan", success=1, hour=i, model=None, effort=None, fast=None)
        out = self.dir / "out.json"
        self.assertEqual(self.run_main(out=out), 0)
        rows = {r["provider"]: r for r in json.loads(out.read_text())["rows"]}
        dz = rows["DeepSeek paid (Zen)"]
        self.assertEqual(dz["models"], [{"name": "m", "jobs": 12}, {"name": "zen-fast", "jobs": 6},
                                        {"name": "zen-slow", "jobs": 3}])
        self.assertEqual(dz["efforts"], [{"name": "high", "jobs": 15}, {"name": "low", "jobs": 6}])
        self.assertEqual(dz["speeds"], [{"name": "fast", "jobs": 6}])
        hm = rows["Hamster"]
        self.assertEqual((hm["models"], hm["efforts"], hm["speeds"]), ([], [], []))
        private = {"cost_usd", "quota", "token_kinds", "cost_periods", "job_mix", "wait_s", "run_min", "cost_jobs"}
        for row in rows.values():
            self.assertTrue(private.isdisjoint(row))

    def test_speed_setting_reads_fast(self):
        for i in range(4):
            self.job("deepseek", "review", success=1, hour=40 + i, fast=1)
        for i in range(2):
            self.job("deepseek", "review", success=1, hour=44 + i, fast=0)
        for i in range(3):
            self.job("deepseek", "review", success=1, hour=46 + i)
        out = self.dir / "out.json"
        self.assertEqual(self.run_main(out=out), 0)
        dz = {r["provider"]: r for r in json.loads(out.read_text())["rows"]}["DeepSeek paid (Zen)"]
        self.assertEqual(dz["speeds"], [{"name": "fast", "jobs": 4}, {"name": "standard", "jobs": 2}])

    def test_effort_default_counts_as_provider_default(self):
        for i in range(3):
            self.job("deepseek", "review", success=1, hour=40 + i, effort="default")
        for i in range(2):
            self.job("deepseek", "review", success=1, hour=43 + i, effort="provider default")
        for i in range(2):
            self.job("deepseek", "review", success=1, hour=45 + i, effort="low")
        out = self.dir / "out.json"
        self.assertEqual(self.run_main(out=out), 0)
        dz = {r["provider"]: r for r in json.loads(out.read_text())["rows"]}["DeepSeek paid (Zen)"]
        self.assertEqual(dz["efforts"], [{"name": "high", "jobs": 12}, {"name": "provider default", "jobs": 5},
                                        {"name": "low", "jobs": 2}])

    def test_model_nosuchmodel_stays_out_of_models(self):
        for i in range(5):
            self.job("deepseek", "review", success=1, hour=40 + i, model="nosuchmodel")
        for i in range(2):
            self.job("deepseek", "review", success=1, hour=45 + i, model="keepme")
        out = self.dir / "out.json"
        self.assertEqual(self.run_main(out=out), 0)
        data = json.loads(out.read_text())
        dz = {r["provider"]: r for r in data["rows"]}["DeepSeek paid (Zen)"]
        self.assertEqual(dz["models"], [{"name": "m", "jobs": 12}, {"name": "keepme", "jobs": 2}])
        self.assertEqual(dz["jobs"], 19)
        self.assertNotIn("nosuchmodel", out.read_text())

    def test_private_file_written_and_refused_in_repo(self):
        priv = self.dir / "private.json"
        self.assertEqual(self.run_main("--private", str(priv)), 0)
        self.assertIn("providers", json.loads(priv.read_text()))
        in_repo = lbd.REPO / "research" / "lane-bench" / "should-not-exist.json"
        self.assertEqual(self.run_main("--private", str(in_repo), out=self.dir / "x.json"), 1)
        self.assertFalse(in_repo.exists())

    def test_repo_roots_starts_with_the_checkout(self):
        self.assertEqual(lbd.repo_roots()[0], lbd.REPO)

    def test_private_refuses_a_path_in_any_repo_worktree(self):
        other = self.dir / "worktree"
        other.mkdir()
        with mock.patch.object(lbd, "repo_roots", return_value=[lbd.REPO, other]):
            self.assertEqual(self.run_main("--private", str(other / "leak.json"), out=self.dir / "x.json"), 1)
            self.assertFalse((other / "leak.json").exists())
            self.assertEqual(self.run_main("--private", str(self.dir / "private.json")), 0)

    def test_private_refuses_symlink_inside_repo_pointing_outside(self):
        repo = self.dir / "repo"
        repo.mkdir()
        outside = self.dir / "outside.json"
        link = repo / "leak.json"
        link.symlink_to(outside)
        with mock.patch.object(lbd, "repo_roots", return_value=[repo]):
            self.assertEqual(self.run_main("--private", str(link), out=self.dir / "x.json"), 1)
        self.assertTrue(link.is_symlink())
        self.assertFalse(outside.exists())

    def test_symlinked_meter_and_quota_inputs_are_refused(self):
        for name, content in (("METERS.md", f"fireworks weekly=100 at={stamp(UNTIL).replace('T', ' ')}\n"),
                              ("QUOTA_LOG.tsv", "12-22 01:00Z\t2\t10\t43\t1.0\n")):
            with self.subTest(name=name):
                target = self.dir / "outside.txt"
                target.write_text(content)
                link = self.dir / name
                link.symlink_to(target)
                out = self.dir / f"{name}.json"
                out.write_text("PUBLISHED")
                self.assertEqual(self.run_main(out=out), 1)
                self.assertEqual(out.read_text(), "PUBLISHED")
                link.unlink()

    def test_unknown_lane_with_ten_jobs_keeps_published_file(self):
        out = self.dir / "out.json"
        out.write_text("PUBLISHED")
        for i in range(10):
            self.job("mystery", "build", success=1, landed=0, hour=i)
        self.assertEqual(self.run_main(out=out), 1)
        self.assertEqual(out.read_text(), "PUBLISHED")

    def test_missing_plan_price_exits_non_zero(self):
        out = self.dir / "out.json"
        out.write_text("PUBLISHED")
        self.con.execute("DELETE FROM lane_hist")
        self.con.commit()
        self.assertEqual(self.run_main(out=out), 1)
        self.assertEqual(out.read_text(), "PUBLISHED")

    def test_private_object_has_every_group_and_left_out(self):
        priv = self.dir / "private.json"
        for i in range(3):  # a small group and a private-only group (no public row)
            self.job("apiopus", "build", success=1, landed=1 if i == 0 else 0, hour=i, cost=0.5)
        self.job("hamster", "review", success=0, hour=1)
        self.job("mystery", "scan", success=1, hour=2)  # unknown lane, under 10 jobs: left out
        self.assertEqual(self.run_main("--private", str(priv)), 0)
        data = json.loads(priv.read_text())
        self.assertEqual(data["left_out"], {"jobs": 1, "lanes": ["mystery"]})
        self.assertEqual(data["window"], {"from": "2026-12-20T08:00Z", "to": "2026-12-22T08:00Z", "hours": 48})
        byid = {p["id"]: p for p in data["providers"]}
        self.assertEqual(set(byid), {"fireworks", "deepseek-paid", "claude-large", "hamster", "opencode-free"})
        self.assertEqual(byid["claude-large"]["jobs"], 3)
        self.assertEqual(byid["claude-large"]["cost_landed"], 1)
        self.assertEqual(byid["hamster"]["finished_jobs"], 0)
        self.assertEqual(byid["deepseek-paid"]["cost_good"], 9)
        self.assertEqual(byid["fireworks"]["cost_periods"], [{"usd_month": 8.0, "hours": 48.0}])
        self.assertEqual(set(byid["fireworks"]), {"id", "name", "kind", "jobs", "finished_jobs", "good_jobs",
            "success_pct", "build_briefs", "landed_builds", "land_pct", "cost_usd", "cost_jobs", "cost_good",
            "cost_landed", "cents_per_good_job", "cents_per_landed_build", "cost_periods", "tokens_per_good_job",
            "tokens_jobs", "token_kinds", "tokens_per_s", "speed_jobs", "wait_s", "wait_jobs", "run_min", "run_jobs",
            "models", "efforts", "job_mix", "quota"})
        self.assertEqual(len(data["jobs"]), 12 + 12 + 10 + 3 + 1)  # the unknown lane's job is left out
        out = self.dir / "out.json"
        self.run_main(out=out)
        names = [r["provider"] for r in json.loads(out.read_text())["rows"]]
        self.assertNotIn("Claude API (larger models)", names)
        notes = " ".join(json.loads(out.read_text())["notes"])
        self.assertNotIn("apiopus", notes)
        self.assertNotIn("mystery", notes)  # the notes never name a lane id
        self.assertIn("models larger than Haiku are not shown", notes)
        self.assertEqual(sorted(names), ["DeepSeek paid (Zen)", "Fireworks", "OpenCode Free"])  # 10+ jobs only

    def test_state_is_landed_only_for_builds(self):
        priv = self.dir / "private.json"
        self.job("omp", "review", success=1, landed=1, hour=5)  # a landed review is a good job, not landed
        self.assertEqual(self.run_main("--private", str(priv)), 0)
        rows = json.loads(priv.read_text())["jobs"]
        self.assertTrue(all(r[3] != 2 for r in rows if r[4] == "r"))
        self.assertIn(2, {r[3] for r in rows if r[4] == "b"})

    def test_price_rows_after_window_end_are_ignored(self):
        priv = self.dir / "private.json"
        self.con.execute("INSERT INTO lane_hist VALUES ('fireworks', ?, 999.0, 'month')", (stamp(UNTIL + dt.timedelta(hours=1)),))
        self.con.commit()
        self.assertEqual(self.run_main("--private", str(priv)), 0)
        fw = {p["id"]: p for p in json.loads(priv.read_text())["providers"]}["fireworks"]
        self.assertEqual(fw["cost_periods"], [{"usd_month": 8.0, "hours": 48.0}])

    def test_missing_database_exits_non_zero(self):
        self.assertEqual(lbd.main(["--db", str(self.dir / "none.db"), "--out", str(self.dir / "o.json"),
                                   "--now", stamp(UNTIL)]), 1)


class SpeedRows(unittest.TestCase):
    """The per-route speed rows, on a tiny fixture spread over the week before --now."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "telemetry.db"
        self.con = sqlite3.connect(self.db)
        self.con.executescript("""
CREATE TABLE jobs (id TEXT PRIMARY KEY, lane TEXT, brief_type TEXT, brief_id TEXT, started TEXT, dur_s REAL,
  wait_s REAL, tps REAL, cost_usd REAL, landed INTEGER DEFAULT 0, success INTEGER, ok INTEGER, model_key TEXT, effort TEXT,
  fast INTEGER, boost INTEGER, tok_in_fresh INTEGER, tok_cache_read INTEGER, tok_output INTEGER, model_res TEXT, model_req TEXT);
""")
        self.n = 0

    def job(self, lane, model, tps, hour, fast=None, resolved=None):
        self.n += 1
        t = UNTIL - dt.timedelta(hours=hour)
        self.con.execute("INSERT INTO jobs (id, lane, brief_type, brief_id, started, dur_s, wait_s, tps, cost_usd,"
                         " landed, success, ok, model_key, effort, fast) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (f"s{self.n}", lane, "scan", "b", t.strftime("%Y-%m-%dT%H:%MZ"), 60.0, 5.0, tps, None,
                          0, 1, 1, model, "high", fast))
        self.con.execute("UPDATE jobs SET model_res=? WHERE id=?", (resolved, f"s{self.n}"))
        self.con.commit()

    def speeds(self):
        return lbd.speed_rows(self.con, UNTIL)

    def test_rows_carry_provider_tier_model_n_and_both_speeds(self):
        for i in range(25):  # one provider, regular route, 25 runs
            self.job("deepseek", "org/deepseek-chat", 10 + i, hour=1 + i)
        rows = self.speeds()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["provider"], row["tier"], row["model"]), ("DeepSeek paid (Zen)", "regular", "deepseek-chat"))
        self.assertEqual(row["n"], 25)
        self.assertEqual((row["median_tps"], row["p90_tps"]), (22.0, 32.0))

    def test_tier_comes_from_the_model_name_or_the_fast_flag(self):
        for i in range(25):
            self.job("deepseek", "zen-flex", 5, hour=1 + i)
        for i in range(25):
            self.job("godeepseek", "zen-ultra", 6, hour=1 + i)  # OpenCode Go's ultra fast route
        for i in range(25):
            self.job("deepseek", "zen-priority", 7, hour=1 + i)
        for i in range(25):
            self.job("deepseek", "plain", 8, hour=1 + i, fast=1)
        for i in range(25):
            self.job("deepseek", "plain", 9, hour=1 + i)
        rows = {(r["provider"], r["tier"]): r for r in self.speeds()}
        self.assertEqual(sorted(rows), [("DeepSeek paid (Zen)", "fast"), ("DeepSeek paid (Zen)", "flex"),
                                        ("DeepSeek paid (Zen)", "priority"), ("DeepSeek paid (Zen)", "regular"),
                                        ("OpenCode Go", "ultra fast")])
        self.assertEqual(rows[("DeepSeek paid (Zen)", "fast")]["model"], "plain")
        self.assertEqual(rows[("OpenCode Go", "ultra fast")]["model"], "zen-ultra")
        self.assertEqual(rows[("DeepSeek paid (Zen)", "fast")]["n"], 25)
        self.assertEqual(rows[("DeepSeek paid (Zen)", "regular")]["n"], 25)

    def test_resolved_route_name_sets_the_tier(self):
        for i in range(25):
            self.job("fireworks", "m", 9, hour=1 + i, fast=0, resolved="x/routers/m-ultrafast")
        self.assertEqual([(r["tier"], r["model"]) for r in self.speeds()], [("ultra fast", "m")])

    def test_keeps_rows_with_twenty_runs_or_more_only(self):
        for i in range(19):
            self.job("deepseek", "m", 5, hour=1 + i)
        for i in range(20):
            self.job("fireworks", "m", 6, hour=1 + i)
        rows = self.speeds()
        self.assertEqual([r["provider"] for r in rows], ["Fireworks"])
        self.assertEqual(rows[0]["n"], 20)

    def test_skips_unmeasured_unknown_models_and_private_groups(self):
        for i in range(25):
            self.job("deepseek", None, 5, hour=1 + i)
        for i in range(25):
            self.job("deepseek", "nosuchmodel", 5, hour=1 + i)
        for i in range(25):
            self.job("deepseek", "m", 0, hour=1 + i)
        for i in range(25):
            self.job("apihaiku", "m", 5, hour=1 + i)  # Claude API (Haiku): public
        for i in range(25):
            self.job("apiopus", "m", 5, hour=1 + i)  # Claude API (larger models): private only
        names = [r["provider"] for r in self.speeds()]
        self.assertEqual(names, ["Claude API (Haiku)"])
        self.assertNotIn("Claude API (larger models)", names)

    def test_rows_sort_fastest_median_first(self):
        for i in range(25):
            self.job("deepseek", "m", 3, hour=1 + i)
        for i in range(25):
            self.job("fireworks", "m", 9, hour=1 + i)
        rows = self.speeds()
        self.assertEqual([r["provider"] for r in rows], ["Fireworks", "DeepSeek paid (Zen)"])
        self.assertGreater(rows[0]["median_tps"], rows[1]["median_tps"])


if __name__ == "__main__":
    unittest.main()
