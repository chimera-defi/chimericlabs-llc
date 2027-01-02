#!/usr/bin/env python3
"""Tests for commit_sweep.py, build_daily.py and validate_daily.py. Run: python3 -I scripts/token-usage/test_daily.py"""
import csv
import datetime
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_daily  # noqa: E402
import commit_sweep  # noqa: E402
import delegate_yield  # noqa: E402
import lane_bench  # noqa: E402
import validate_daily  # noqa: E402


def git(d, *a, env=None):
    e = dict(os.environ, GIT_AUTHOR_NAME="chimera", GIT_AUTHOR_EMAIL="c@x", GIT_COMMITTER_NAME="chimera", GIT_COMMITTER_EMAIL="c@x", **(env or {}))
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, check=True, env=e).stdout.strip()


class Sweep(unittest.TestCase):
    def test_same_rows_from_any_worktree_and_rewritten_refs_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            main, wt = os.path.join(t, "repo"), os.path.join(t, "repo-wt")
            os.mkdir(main)
            git(main, "init", "-q", "-b", "main")
            for i in range(3):
                open(os.path.join(main, f"f{i}.py"), "w").write("x\n" * (i + 1))
                git(main, "add", "."); git(main, "commit", "-q", "-m", f"c{i}")
            git(main, "worktree", "add", "-q", "-b", "feat", wt)
            open(os.path.join(wt, "b.py"), "w").write("y\n")
            git(wt, "add", "."); git(wt, "commit", "-q", "-m", "feat work", env={"GIT_AUTHOR_DATE": "2026-10-01T23:30:00-05:00"})
            git(main, "checkout", "-q", "--detach", "main")
            git(main, "commit", "-q", "--allow-empty", "-m", "pre-rewrite copy")
            git(main, "update-ref", "refs/rewritten/heads/old", "HEAD")
            git(main, "checkout", "-q", "main")
            common = os.path.join(main, ".git")
            cache = {}
            a = [r for r, _ in commit_sweep.sweep_store(common, main, cache)]
            b = [r for r, _ in commit_sweep.sweep_store(common, wt, {})]
            self.assertEqual(sorted(a), sorted(b))
            self.assertEqual([r for r, _ in commit_sweep.sweep_store(common, main, cache)], a)  # warm SHA cache gives the same rows
            subjects = {r[10] for r in a}
            self.assertEqual(subjects, {"c0", "c1", "c2", "feat work"})  # the refs/rewritten commit is not counted
            feat = next(r for r in a if r[10] == "feat work")
            self.assertEqual(feat[2], "2026-10-02")  # 23:30 at -05:00 is 04:30 UTC the next day
            self.assertEqual(feat[9], 0)  # not on main

    def test_repo_without_commits_gives_no_rows(self):
        with tempfile.TemporaryDirectory() as t:
            git(t, "init", "-q", "-b", "master")  # worktree list shows HEAD 000…0 here; it used to be skipped as unreadable
            self.assertEqual(list(commit_sweep.sweep_store(os.path.join(t, ".git"), t, {})), [])

    def test_broken_ref_fails_loudly(self):
        with tempfile.TemporaryDirectory() as t:
            git(t, "init", "-q", "-b", "main")
            git(t, "commit", "-q", "--allow-empty", "-m", "a")
            open(os.path.join(t, ".git/refs/heads/broken"), "w").write("0" * 40 + "\n")
            with self.assertRaises(RuntimeError):
                list(commit_sweep.sweep_store(os.path.join(t, ".git"), t, {}))

    def test_commit_metadata_cannot_inject_rows_or_counts(self):
        with tempfile.TemporaryDirectory() as t:
            git(t, "init", "-q", "-b", "main")
            open(os.path.join(t, "a.py"), "w").write("a\n")
            git(t, "add", ".")
            msg = ("legit\n\nx\x1fEND\n999\t0\tsrc/injected.py\n\x1e" + "f" * 40
                   + "\x1f\x1fchimera\x1fc@x\x1f2026-01-01T00:00:00+00:00\x1ffake\x1fbody\x1fEND\n1\t0\tsrc/fake.py\n")
            git(t, "commit", "-q", "-m", msg)
            cache = {}
            rows = list(commit_sweep.sweep_store(os.path.join(t, ".git"), t, cache))
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(cache), 1)
            self.assertEqual((rows[0][0][7], rows[0][0][11]), (1, 1))

    def test_unreadable_checkout_is_reported(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "bad", ".git"))
            env = dict(os.environ, HOME=t)
            p = subprocess.run([sys.executable, "-I", commit_sweep.__file__, os.path.join(t, "out.csv"),
                                "--roots", t, "--strict"], capture_output=True, text=True, env=env)
            self.assertEqual(p.returncode, 1)
            self.assertIn("WARNING skipped unreadable repo", p.stderr)

    def test_bad_cli_inputs_are_reported_cleanly(self):
        with tempfile.TemporaryDirectory() as t:
            env = dict(os.environ, HOME=t)
            # OUT_CSV that is a directory: the write fails, with a clean message, not a traceback
            p = subprocess.run([sys.executable, "-I", commit_sweep.__file__, t, "--roots", t],
                               capture_output=True, text=True, env=env)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("Traceback", p.stderr)
            self.assertIn("commit_sweep:", p.stderr)
            # a --roots entry that is not a directory: reported instead of silently ignored
            p = subprocess.run([sys.executable, "-I", commit_sweep.__file__, os.path.join(t, "out.csv"),
                                 "--roots", os.path.join(t, "missing")], capture_output=True, text=True, env=env)
            self.assertIn("is not a directory", p.stderr)

    def test_cache_version_stays_when_cli_changes(self):
        import importlib.util, pathlib
        with tempfile.TemporaryDirectory() as t:
            copy = os.path.join(t, "commit_sweep.py")
            src = pathlib.Path(commit_sweep.__file__).read_text()
            open(copy, "w").write(src)
            spec = importlib.util.spec_from_file_location("sweep_before", copy)
            mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
            before = mod.rules_version()
            open(copy, "w").write(src.replace("    args = ap.parse_args()", "    # unrelated CLI comment\n    args = ap.parse_args()"))
            spec = importlib.util.spec_from_file_location("sweep_after", copy)
            mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
            self.assertEqual(mod.rules_version(), before)

    def test_categories(self):
        c = commit_sweep.category
        self.assertEqual(c("package-lock.json"), "noise")
        self.assertEqual(c("data/x.json"), "noise")
        self.assertEqual(c("package.json"), "cfg")
        self.assertEqual(c("src/a.ts"), "src")
        self.assertEqual(c("tests/test_a.py"), "test")
        self.assertEqual(c("dist/a.js"), "noise")
        self.assertEqual(c("README.md"), "doc")

    def test_zero_line_copies_collapse_in_the_daily_table(self):
        with tempfile.TemporaryDirectory() as t:
            repo = os.path.join(t, "repo")
            os.mkdir(repo)
            git(repo, "init", "-q", "-b", "main")
            for _ in range(2):
                git(repo, "commit", "-q", "--allow-empty", "-m", "same empty change",
                    env={"GIT_AUTHOR_DATE": "2026-10-02T12:00:00+00:00"})
            rows = [r for r, _ in commit_sweep.sweep_store(os.path.join(repo, ".git"), repo, {})]
            self.assertEqual(len(rows), 2)
            header = ["sha", "project", "date_utc", "author", "scope", "tools_scoped", "is_merge", "files",
                      "binary_files", "on_main", "subject"] + ["added_" + c for c in commit_sweep.CATS] \
                     + ["removed_" + c for c in commit_sweep.CATS] + ["coauthors"]
            path = os.path.join(t, "commits.csv")
            with open(path, "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(header)
                w.writerows(rows)
            with mock.patch.object(build_daily, "HISTORY_START", "2026-10-02"):
                day = build_daily.load_commits(path, "2026-10-02", "2026-10-02")["2026-10-02"]
            self.assertEqual((day["commits_landed"], day["commits_all_refs"]), (1, 2))

    def test_empty_commits_csv_reports_instead_of_traceback(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "commits.csv")
            open(path, "w").close()
            with self.assertRaises(ValueError):
                build_daily.load_commits(path, "2026-10-02", "2026-10-02")


def commit_row(sha, d, added, removed, files=1, tools="", on_main=1, merge=False, scope="operator", project="p"):
    r = dict.fromkeys(["sha", "project", "date_utc", "author", "scope", "tools_scoped", "is_merge", "files", "binary_files", "on_main", "subject", "coauthors"], "")
    r.update(sha=sha, project=project, date_utc=d, author="chimera", scope=scope, tools_scoped=tools, is_merge=str(merge), files=str(files), binary_files="0", on_main=str(on_main), subject="s")
    for c in commit_sweep.CATS:
        r["added_" + c] = r["removed_" + c] = "0"
    r["added_src"], r["removed_src"] = str(added), str(removed)
    return r


def write_commits(path, rows):
    cols = list(rows[0].keys())
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader(); w.writerows(rows)


def data_json(path, days, rows, last):
    json.dump({"coverage": {"token_start": days[1]}, "partial_today": last, "data_through": last + " 05:00:00 UTC", "rows": rows, "commits": [{"date": d} for d in days], "loc": {"daily": []}}, open(path, "w"))


class Daily(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {
            "TOKEN_USAGE_OPENCODE_DB": os.path.join(self.t, "missing-opencode.db"),
            "SWARM_TELEMETRY_DB": os.path.join(self.t, "missing-telemetry.db"),
            "TOKEN_USAGE_DEVIN_DB": os.path.join(self.t, "missing-devin.db"),
        })
        env.start()
        self.addCleanup(env.stop)
        self.c, self.j, self.o = (os.path.join(self.t, n) for n in ("c.csv", "d.json", "o.csv"))
        self.days = ["2026-09-30", "2026-10-01", "2026-10-02", "2026-10-03"]
        rows = [
            dict(commit_row("a", "2026-10-01", 10, 2, tools="claude|codex"), coauthors="DeepSeek V4.1 Flash"),
            commit_row("b", "2026-10-01", 10, 2, tools="claude|codex"),  # same change after a rebase: counted once
            dict(commit_row("b2", "2026-10-01", 10, 2), subject="other change, same size"),  # different message: kept
            commit_row("c", "2026-10-01", 5, 0, on_main=0),            # branch copy of a squash: all_refs only
            dict(commit_row("d", "2026-10-02", 100000, 0, files=500), coauthors="Devin SWE 2.1"),  # bulk import: no code lines
            commit_row("e", "2026-10-02", 1, 1, merge=True),
            commit_row("f", "2026-10-02", 3, 0, scope="third_party"),
            dict(commit_row("g", "2026-10-03", 4, 4, tools="codex"), coauthors="GPT-6.3 Astra"),
            commit_row("h", "2026-09-30", 6, 0),                       # before the tokens begin: still a commit
        ]
        write_commits(self.c, rows)
        tok = [
            ["2026-10-01", "claude_transcripts:cli", 1, 2, 3, 4, 1],
            ["2026-10-02", "codex_corrected", None, None, None, None, None, 50],
            ["2026-10-02", "devin", None, None, None, None, None, 30],
            ["2026-10-02", "deepseek-go", None, None, None, None, None, 40],
            ["2026-10-02", "gemini_antigravity", None, None, None, None, None, 50],
            ["2026-10-02", "grok_log", None, None, None, None, None, 60],
            ["2026-10-02", "subq_savant", None, None, None, None, None, 70],
            ["2026-10-02", "deepseek-v4.1-flash-free", None, None, None, None, None, 80],
            ["2026-10-02", "hy4-flash-free", None, None, None, None, None, 90],
            ["2026-10-02", "mimo-v2.6-flash-free", None, None, None, None, None, 100],
            ["2026-10-02", "some_other_client", None, None, None, None, None, 11],
            ["2026-10-03", "codex_corrected", None, None, None, None, None, 7],
        ]
        data_json(self.j, self.days, tok, "2026-10-03")
        self.old_start = build_daily.HISTORY_START
        build_daily.HISTORY_START = validate_daily.HISTORY_START = "2026-09-30"  # one day before the tokens begin
        self.addCleanup(lambda: setattr(build_daily, "HISTORY_START", self.old_start) or setattr(validate_daily, "HISTORY_START", self.old_start))
        self.m = os.path.join(self.t, "monthly.csv")
        build_daily.sys.argv = ["x", self.c, self.j, self.o]
        build_daily.main()
        self.rows = {r["date"]: r for r in csv.DictReader(open(self.o))}

    def test_counts(self):
        r = self.rows
        self.assertEqual((r["2026-10-01"]["commits_landed"], r["2026-10-01"]["commits_all_refs"], r["2026-10-01"]["commits_landed_claude_codex"]), ("2", "4", "1"))
        self.assertEqual((r["2026-10-02"]["commits_landed"], r["2026-10-02"]["commits_merge"], r["2026-10-02"]["code_touched"], r["2026-10-02"]["all_added_raw"]), ("1", "1", "0", "100001"))
        self.assertEqual(r["2026-10-03"]["day_status"], "partial")
        self.assertEqual((r["2026-09-30"]["commits_landed"], r["2026-09-30"]["claude_token_status"], r["2026-09-30"]["tokens_total"]), ("1", "before_start", "0"))
        self.assertEqual((r["2026-10-01"]["tokens_claude"], r["2026-10-02"]["tokens_codex"], r["2026-10-02"]["claude_token_status"]), ("10", "50", "unmeasured"))
        self.assertEqual([r["2026-10-02"][c] for c in build_daily.TOKEN_PROVIDER_COLUMNS],
                         ["0", "50", "40", "30", "50", "60", "70", "270", "11"])
        self.assertEqual(r["2026-10-02"]["tokens_total"], "581")
        for row in r.values():
            self.assertEqual(int(row["tokens_total"]), sum(int(row[c]) for c in build_daily.TOKEN_PROVIDER_COLUMNS))
            self.assertEqual(int(row["commits_landed"]), sum(int(row[c]) for c in build_daily.LANE_COLUMNS))
            self.assertEqual(int(row["code_added"]), sum(int(row[c]) for c in build_daily.CODE_LANE_COLUMNS))

    def test_daily_through_sets_the_table_end_even_before_partial_today(self):
        out = os.path.join(self.t, "through.csv")
        with mock.patch.dict(os.environ, {"DAILY_THROUGH": "2026-10-02"}):
            build_daily.sys.argv = ["x", self.c, self.j, out]
            build_daily.main()
        last = list(csv.DictReader(open(out)))[-1]
        self.assertEqual((last["date"], last["day_status"]), ("2026-10-02", "partial"))

    def test_daily_through_non_canonical_date_is_normalized(self):
        out = os.path.join(self.t, "through.csv")
        with mock.patch.dict(os.environ, {"DAILY_THROUGH": "20261002"}):
            build_daily.sys.argv = ["x", self.c, self.j, out]
            build_daily.main()
        last = list(csv.DictReader(open(out)))[-1]
        self.assertEqual((last["date"], last["day_status"]), ("2026-10-02", "partial"))

    def test_lane_columns_follow_trailers_and_author(self):
        r = self.rows
        self.assertEqual((r["2026-10-01"]["commits_landed_deepseek"], r["2026-10-01"]["commits_landed_unattributed"],
                          r["2026-10-01"]["code_added_deepseek"], r["2026-10-01"]["code_added_unattributed"]),
                         ("1", "1", "10", "10"))
        self.assertEqual((r["2026-10-02"]["commits_landed_devin"], r["2026-10-02"]["code_added_devin"]), ("1", "0"))
        self.assertEqual((r["2026-10-03"]["commits_landed_codex_lane"], r["2026-10-03"]["code_added_codex_lane"]), ("1", "4"))
        self.assertEqual((r["2026-09-30"]["commits_landed_unattributed"], r["2026-09-30"]["code_added_unattributed"]), ("1", "6"))


    def test_local_delegate_sources_fill_missing_providers(self):
        oc, dv = os.path.join(self.t, "opencode.db"), os.path.join(self.t, "devin.db")
        con = sqlite3.connect(oc)
        con.execute("create table session(model text, time_created integer, tokens_input integer, tokens_output integer, tokens_reasoning integer, tokens_cache_read integer, tokens_cache_write integer, cost real)")
        ts = int(datetime.datetime(2026, 10, 2, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)
        for model, tokens in [
            ({"providerID": "opencode-go", "id": "deepseek-v4.1-flash"}, 100),
            ({"providerID": "opencode", "id": "deepseek-v4.1-flash-free"}, 20),
            ({"providerID": "opencode", "id": "hy4-flash-free"}, 30),
            ({"providerID": "opencode", "id": "mimo-v2.6-flash-free"}, 40),
            ({"providerID": "opencode", "id": "subq-savant-1.4-free"}, 50),
        ]:
            con.execute("insert into session values(?,?,?,?,?,?,?,?)", (json.dumps(model), ts, tokens, 0, 0, 0, 0, 0))
        con.commit(); con.close()
        con = sqlite3.connect(dv)
        con.execute("create table sessions(id text, created_at integer, metadata text)")
        con.execute("create table message_nodes(session_id text, chat_message text)")
        con.execute("insert into sessions values('s1', ?, '{}')", (int(datetime.datetime(2026, 10, 3, 12, tzinfo=datetime.timezone.utc).timestamp()),))
        msg = {"message_id": "m1", "metadata": {"metrics": {"input_tokens": 7, "output_tokens": 3, "cache_read_tokens": 5, "cache_creation_tokens": 1}}}
        con.execute("insert into message_nodes values('s1', ?)", (json.dumps(msg),))
        con.execute("insert into message_nodes values('s1', ?)", (json.dumps(msg),))
        con.execute("insert into message_nodes values('s1', ?)", ('{not json input_tokens',))  # malformed row skipped, not the whole session
        con.execute("insert into message_nodes values('s1', ?)", (json.dumps({"message_id": "m2", "content": "input_tokens"}),))
        con.commit(); con.close()
        data = {"coverage": {"token_start": "2026-10-01"}, "rows": []}
        out = {d: dict.fromkeys(build_daily.COLUMNS[2:], 0) for d in ("2026-10-02", "2026-10-03")}
        with mock.patch.dict(os.environ, {"TOKEN_USAGE_OPENCODE_DB": oc, "TOKEN_USAGE_DEVIN_DB": dv}):
            build_daily.load_tokens(data, out)
            self.assertEqual([out["2026-10-02"][c] for c in build_daily.TOKEN_PROVIDER_COLUMNS],
                             [0, 0, 100, 0, 0, 0, 50, 90, 0])
            self.assertEqual(out["2026-10-03"]["tokens_devin"], 16)
            data["rows"] = [["2026-10-03", "devin_daily", None, None, None, None, None, 999]]
            out = {d: dict.fromkeys(build_daily.COLUMNS[2:], 0) for d in ("2026-10-03",)}
            build_daily.load_tokens(data, out)
            self.assertEqual(out["2026-10-03"]["tokens_devin"], 999)

    def test_malformed_token_start_is_rejected(self):
        data = {"coverage": {"token_start": "not-a-date"}, "rows": []}
        out = {"2026-10-02": dict.fromkeys(build_daily.COLUMNS[2:], 0)}
        with self.assertRaisesRegex(ValueError, "token_start"):
            build_daily.load_tokens(data, out)

    def test_validate_catches_broken_mapping(self):
        rows = list(csv.reader(open(self.o)))
        header = rows[0]
        i = header.index("tokens_deepseek")
        d = next(j for j, r in enumerate(rows) if r[0] == "2026-10-02")
        rows[d][i] = "41"
        rows[d][header.index("tokens_total")] = str(int(rows[d][header.index("tokens_total")]) + 1)
        csv.writer(open(self.o, "w", newline="")).writerows(rows)
        self.assertTrue(any("table tokens" in e and "2026-10-02" in e for e in validate_daily.validate(self.o, self.j, legacy=True)[0]))

    def test_validate(self):
        self.assertEqual(validate_daily.validate(self.o, self.j, legacy=True)[0], [])
        self.assertTrue(any('no "daily"' in e for e in validate_daily.validate(self.o, self.j)[0]))
        d = json.load(open(self.j)); d["daily"] = list(csv.DictReader(open(self.o)))
        d["loc"]["daily"] = [{"date": r["date"], "actor": "human", "added": int(r["code_added"]), "removed": int(r["code_removed"])} for r in d["daily"]]
        json.dump(d, open(self.j, "w"))
        d["commits"] = [dict(x, total=int(r["commits_landed"])) for x, r in zip(d["commits"], csv.DictReader(open(self.o)))]
        json.dump(d, open(self.j, "w"))
        self.assertEqual(validate_daily.validate(self.o, self.j)[0], [])
        d["commits"][0]["total"] = 99999
        json.dump(d, open(self.j, "w"))
        self.assertTrue(any("page total 99999" in e for e in validate_daily.validate(self.o, self.j)[0]))

    def test_default_monthly_is_optional_but_explicit_missing_fails(self):
        os.remove(self.m)
        with mock.patch.object(sys, "argv", ["validate_daily.py", self.o, self.j, "--legacy"]):
            with self.assertRaises(SystemExit) as cm:
                validate_daily.main()
        self.assertEqual(cm.exception.code, 0)
        with mock.patch.object(sys, "argv", ["validate_daily.py", self.o, self.j, "--legacy", "--monthly", self.m]):
            with self.assertRaises(SystemExit) as cm:
                validate_daily.main()
        self.assertEqual(cm.exception.code, 1)

    def test_monthly_is_exact_sum(self):
        m = {r["month"]: r for r in csv.DictReader(open(self.m))}
        self.assertEqual(sorted(m), ["2026-09", "2026-10"])
        self.assertEqual((m["2026-10"]["commits_landed"], m["2026-10"]["days"], m["2026-09"]["days"]), ("4", "2", "1"))  # Oct 3 is partial: summed, not counted
        self.assertEqual(validate_daily.validate(self.o, self.j, legacy=True, monthly_csv=self.m)[0], [])
        rows = list(csv.reader(open(self.m)))
        rows[1][1] = "999"
        csv.writer(open(self.m, "w", newline="")).writerows(rows)
        self.assertTrue(any("monthly 2026-09" in e for e in validate_daily.validate(self.o, self.j, legacy=True, monthly_csv=self.m)[0]))

    def test_monthly_days_count_complete_days_in_december(self):
        def dec(complete, partial=False):
            rows = [dict.fromkeys(build_daily.MONTHLY_COLUMNS, 0) for _ in range(complete)]
            for i, r in enumerate(rows, 1):
                r.update(date=f"2026-12-{i:02d}", day_status="complete", commits_landed=1)
            if partial:
                rows.append(dict.fromkeys(build_daily.MONTHLY_COLUMNS, 0))
                rows[-1].update(date=f"2026-12-{complete + 1:02d}", day_status="partial", commits_landed=1)
            return rows
        # Dec 31 still filling: 30 complete days, partial day summed but not counted (never 31)
        got = build_daily.monthly(dec(30, partial=True))["2026-12"]
        self.assertEqual((got["days"], got["commits_landed"]), (30, 31))
        # Dec 30 still filling: 29 complete days
        self.assertEqual(build_daily.monthly(dec(29, partial=True))["2026-12"]["days"], 29)
        # December complete: all 31 days counted
        self.assertEqual(build_daily.monthly(dec(31))["2026-12"]["days"], 31)

    def test_validate_catches_disagreement(self):
        d = json.load(open(self.j)); d["commits"] = d["commits"][:-1]; d["rows"][0][2] = 999
        json.dump(d, open(self.j, "w"))
        errs = validate_daily.validate(self.o, self.j, legacy=True)[0]
        self.assertTrue(any("commits covers 3 of 4" in e for e in validate_daily.validate(self.o, self.j)[0]), errs)
        self.assertTrue(any("table tokens" in e for e in errs), errs)
        rows = list(csv.reader(open(self.o)))
        del rows[2]
        csv.writer(open(self.o, "w", newline="")).writerows(rows)
        self.assertTrue(any("contiguous" in e for e in validate_daily.validate(self.o, self.j, legacy=True)[0]))

    def _rewrite_daily(self, change):
        with open(self.o, newline="") as fh:
            rows = list(csv.reader(fh))
        change(rows[0], rows)
        with open(self.o, "w", newline="") as fh:
            csv.writer(fh).writerows(rows)

    def test_validate_rejects_loc_daily_after_the_table_range(self):
        d = json.load(open(self.j))
        d["loc"]["daily"] = [
            {"date": "2026-09-29", "actor": "all", "added": 1, "removed": 1},
            {"date": "2026-10-04", "actor": "all", "added": 1, "removed": 1},
        ]
        json.dump(d, open(self.j, "w"))
        errors, warnings = validate_daily.validate(self.o, self.j, legacy=True)
        self.assertTrue(any("loc.daily" in e and "2026-10-04" in e for e in errors), errors)
        self.assertTrue(any("pre-window" in w and "1 days" in w for w in warnings), warnings)

    def test_validate_rejects_invalid_day_status_before_the_last_row(self):
        def change(header, rows):
            i = header.index("day_status")
            next(r for r in rows[1:] if r[i] == "complete")[i] = "bogus"
        self._rewrite_daily(change)
        errs = validate_daily.validate(self.o, self.j, legacy=True)[0]
        self.assertTrue(any("day_status" in e for e in errs), errs)

    def test_validate_rejects_all_refs_below_landed_plus_merge(self):
        def change(header, rows):
            i_date, i_all, i_merge, i_landed = (header.index(c) for c in ("date", "commits_all_refs", "commits_merge", "commits_landed"))
            r = next(r for r in rows[1:] if r[i_date] == "2026-10-02")
            self.assertEqual((r[i_landed], r[i_merge], r[i_all]), ("1", "1", "2"))
            r[i_all] = "1"
        self._rewrite_daily(change)
        errs = validate_daily.validate(self.o, self.j, legacy=True)[0]
        self.assertTrue(any("all-refs" in e and "2026-10-02" in e for e in errs), errs)

    def test_validate_rejects_negative_values(self):
        def change(header, rows):
            i_date, i_removed, i_touched = (header.index(c) for c in ("date", "code_removed", "code_touched"))
            r = next(r for r in rows[1:] if r[i_date] == "2026-10-03")
            self.assertEqual((r[i_removed], r[i_touched]), ("4", "8"))
            r[i_removed], r[i_touched] = "-1", "3"
        self._rewrite_daily(change)
        errs = validate_daily.validate(self.o, self.j, legacy=True)[0]
        self.assertTrue(any("negative" in e for e in errs), errs)

    def test_validate_rejects_code_lines_above_raw_all_lines(self):
        def change(header, rows):
            i_date, i_code_added, i_code_removed, i_raw_added, i_raw_removed = (
                header.index(c) for c in ("date", "code_added", "code_removed", "all_added_raw", "all_removed_raw"))
            r = next(r for r in rows[1:] if r[i_date] == "2026-10-03")
            self.assertEqual((r[i_code_added], r[i_code_removed], r[i_raw_added], r[i_raw_removed]), ("4", "4", "4", "4"))
            r[i_raw_added], r[i_raw_removed] = "3", "3"
        self._rewrite_daily(change)
        errs = validate_daily.validate(self.o, self.j, legacy=True)[0]
        self.assertTrue(any("all-lines" in e and "2026-10-03" in e for e in errs), errs)

    def test_validate_rejects_duplicate_month_rows(self):
        with open(self.m, newline="") as fh:
            rows = list(csv.reader(fh))
        rows.append(list(rows[-1]))
        with open(self.m, "w", newline="") as fh:
            csv.writer(fh).writerows(rows)
        errs = validate_daily.validate(self.o, self.j, legacy=True, monthly_csv=self.m)[0]
        self.assertTrue(any("duplicate" in e and "2026-10" in e for e in errs), errs)

    def test_validate_rejects_malformed_partial_today(self):
        d = json.load(open(self.j)); d["partial_today"] = "not-a-date"
        json.dump(d, open(self.j, "w"))
        errs = validate_daily.validate(self.o, self.j, legacy=True)[0]
        self.assertTrue(any("partial_today" in e for e in errs), errs)

    def test_validate_uses_the_build_provider_mapping_for_token_status(self):
        with open(self.j) as fh:
            d = json.load(fh)
        self.assertEqual(d["rows"][0][1], "claude_transcripts:cli")
        d["rows"][0][1] = "Claude_transcripts:cli"
        with open(self.j, "w") as fh:
            json.dump(d, fh)
        self.assertEqual(validate_daily.validate(self.o, self.j, legacy=True)[0], [])


class DataCommits(unittest.TestCase):
    def test_building_series_uses_the_same_copy_fingerprint(self):
        import importlib.util
        scripts = os.path.dirname(HERE)
        sys.path.insert(0, scripts)
        spec = importlib.util.spec_from_file_location("commits_export", os.path.join(scripts, "data", "commits.py"))
        commits = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(commits)
        with tempfile.TemporaryDirectory() as t:
            unified, map_csv, aliases, out = (os.path.join(t, n) for n in ("u.csv", "m.csv", "a.json", "out"))
            rows = [
                commit_row("a", "2026-10-01", 10, 0),
                commit_row("b", "2026-10-01", 5, 5),  # same total churn, different added/removed: kept
                commit_row("c", "2026-10-02", 0, 0, files=0),
                commit_row("d", "2026-10-02", 0, 0, files=0),  # zero-line copy: collapsed
            ]
            for r in rows:
                r["subject"] = "same change"
            write_commits(unified, rows)
            with open(map_csv, "w", newline="") as fh:
                csv.writer(fh).writerows([["project", "github_repo", "visibility"], ["p", "", "private"]])
            with open(aliases, "w") as fh:
                json.dump({"p": "P"}, fh)
            commits.export(unified, out, map_csv=map_csv, aliases_path=aliases, through="2026-10-02")
            got = {r["date"]: r["commits_landed"] for r in csv.DictReader(open(os.path.join(out, "commits_daily.csv")))}
        self.assertEqual(got, {"2026-10-01": "2", "2026-10-02": "1"})


class DelegateYield(unittest.TestCase):
    def test_author_email_never_reaches_a_model_name(self):
        for who in ("Claude Sonnet 4.6 someone@example.com", "GPT-5 Codex codex@openai.com", "ChatGPT noreply@openai.com",
                    "GPT-5.6-Luna-Med agent-host-luna@local", "Codex Agent codex-agent@local", "GPT-5 codex-agent@local"):
            lane, model = delegate_yield.attribution_of_text(who)
            self.assertTrue(lane, who)
            self.assertNotIn("@", model)
        self.assertEqual(delegate_yield.attribution_of_text("Claude Sonnet 4.6 someone@example.com")[1], "Claude Sonnet 4.6")
        self.assertEqual(delegate_yield.attribution_of_text("GPT-5.6-Luna-Med agent-host-luna@local")[1], "GPT-5.6-Luna-Med")
        self.assertEqual(delegate_yield.attribution_of_text("Codex Agent codex-agent@local")[1], "Codex Agent")

    def test_local_agent_addresses_do_not_reach_a_model_name(self):
        for who, lane, model in (
                ("Codex Agent codex-agent@local", "Codex", "Codex Agent"),
                ("GPT-5.6-Luna-Med agent-host-luna@local", "Codex", "GPT-5.6-Luna-Med")):
            with self.subTest(who=who):
                got_lane, got_model = delegate_yield.attribution_of_text(who)
                self.assertEqual(got_lane, lane)
                self.assertEqual(got_model, model)
                self.assertNotIn("@", got_model)
                self.assertNotIn("agent-host", got_model)

    def test_snapshot_ids_keep_the_model_without_the_at_sign(self):
        for who, model in (("claude-sonnet-4@20250514", "claude-sonnet-4"),
                           ("vertex/claude-3-5-sonnet@20240620", "vertex/claude-3-5-sonnet")):
            self.assertEqual(delegate_yield._clean_name(who), model)
        self.assertEqual(delegate_yield._clean_name("GPT-5 foo@12345678"), "GPT-5")
        self.assertEqual(delegate_yield.attribution_of_text("claude-sonnet-4@20250514")[0], "Claude Sonnet")

    def test_lane_from_coauthors_and_author(self):
        self.assertEqual(delegate_yield.attribution_of_coauthors("DeepSeek V4.1 Flash")[0], "DeepSeek")
        self.assertEqual(delegate_yield.attribution_of_coauthors("Claude Sonnet 5.5|Gemini 4 Neon")[0], "Claude Sonnet")
        self.assertEqual(delegate_yield.attribution_of_coauthors("Chimera|GPT-5 Codex")[0], "Codex")
        self.assertIsNone(delegate_yield.attribution_of_coauthors("Chimera|Claude")[0])
        self.assertEqual(delegate_yield.lane_of_text("Devin SWE 1.6"), "Devin")
    def test_rv_verdict_with_pipe_reason_counts_but_template_does_not(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(delegate_yield, "SWARM", t):
            os.makedirs(os.path.join(t, "out"))
            logs = {"a.log": "End with: VERDICT: land | drop, one reason.\nVERDICT: land | pure refactor, tests pass\n",
                    "b.log": "End with: VERDICT: land | drop, one reason.\n", "c.log": "VERDICT: drop - breaks the build\n"}
            for name, body in logs.items():
                with open(os.path.join(t, "out", name), "w") as fh: fh.write(body)
            status = [["ts", "deepseek", "rv-" + n[0], "ok", "commits=0 sha=", "", n] for n in logs]
            rv = delegate_yield.rv_stats(status)
        self.assertEqual((rv["land"], rv["drop"], rv["other"]), (1, 1, 1))

    def test_canonical_trailers_keep_lane_and_model_version(self):
        self.enterContext(mock.patch.dict(os.environ, {"SWARM_ROUTING": os.devnull}))  # not this host's model aliases
        cases = [
            ("DeepSeek V4.1 Flash <noreply@deepseek.com>", "DeepSeek", "DeepSeek V4.1 Flash"),
            ("DeepSeek V4.1 Flash Free <noreply@deepseek.com>", "DeepSeek free", "DeepSeek V4.1 Flash Free"),
            ("Hy4 Flash Free <noreply@opencode.ai>", "HY4 free", "Hy4 Flash Free"),
            ("MiMo V2.6 Flash Free <noreply@xiaomi.com>", "MiMo free", "MiMo V2.6 Flash Free"),
            ("SubQ Savant 1.4 <noreply@subq.ai>", "SubQ", "SubQ Savant 1.4"),
            ("SubQ <noreply@subq.ai>", "SubQ", "SubQ"),
            ("Grok <noreply@x.ai>", "Grok", "Grok"),
            ("Devin SWE 2.1 <noreply@cognition.ai>", "Devin", "Devin SWE 2.1"),
            ("Devin SWE 2.1 Low <noreply@cognition.ai>", "Devin", "Devin SWE 2.1 Low"),
            ("Devin SWE 2.1 Medium <noreply@cognition.ai>", "Devin", "Devin SWE 2.1 Medium"),
            ("Devin SWE 2.1 High <noreply@cognition.ai>", "Devin", "Devin SWE 2.1 High"),
            ("Devin SWE 2.1 XHigh <noreply@cognition.ai>", "Devin", "Devin SWE 2.1 XHigh"),
            ("Devin SWE 2.1 Max <noreply@cognition.ai>", "Devin", "Devin SWE 2.1 Max"),
            ("Gemini 4 Neon (Medium) <noreply@google.com>", "Gemini", "Gemini 4 Neon (Medium)"),
            ("Claude Sonnet 5.5 <noreply@anthropic.com>", "Claude Sonnet", "Claude Sonnet 5.5"),
            ("Claude Opus 5.5 <noreply@anthropic.com>", "Claude Opus", "Claude Opus 5.5"),
            ("Claude Fable 5.2 <noreply@anthropic.com>", "Claude Fable", "Claude Fable 5.2"),
            ("GPT-6.3 Astra <noreply@openai.com>", "Codex", "GPT-6.3 Astra"),
        ]
        for trailer, lane, model in cases:
            with self.subTest(trailer=trailer):
                self.assertEqual(delegate_yield.attribution_of_coauthors(trailer), (lane, model))
        # old real spellings still parse, and same-version aliases collapse onto the canonical version
        self.assertEqual(delegate_yield.attribution_of_coauthors("deepseek-v4.1-flash <noreply@opencode.ai>"),
                         ("DeepSeek", "DeepSeek V4.1 Flash"))
        self.assertEqual(delegate_yield.attribution_of_coauthors("Codex gpt-6.3-astra <noreply@openai.com>"),
                         ("Codex", "GPT-6.3 Astra"))
        self.assertEqual(delegate_yield.attribution_of_coauthors("SubQ Savant 1.4 Free"), ("SubQ", "SubQ Savant 1.4"))
        self.assertEqual(delegate_yield.attribution_of_coauthors("Devin <devin@cli.devin.ai>"), ("Devin", "Devin"))
        self.assertEqual(delegate_yield.attribution_of_coauthors("opencode-go/deepseek-v4.1-flash <noreply@opencode.ai>"),
                         ("DeepSeek", "DeepSeek V4.1 Flash"))
        self.assertEqual(delegate_yield.receipt_model(["", "devin", "t", "ok", "commits=1 sha=abc dirty=0 model=swe-2-1-max", "1s", "x.log"]),
                         "Devin SWE 2.1 Max")
        self.assertEqual(delegate_yield.receipt_model(["", "deepseek", "t", "ok", "commits=1 sha=abc dirty=0 model=opencode-go/deepseek-v4.1-flash", "1s", "x.log"]),
                         "DeepSeek V4.1 Flash")
        self.assertEqual(delegate_yield.model_of_id("claude-sonnet-4-20250514"), "Claude Sonnet 4")
        self.assertEqual(delegate_yield.model_of_id("anthropic/claude-opus-4-20250514"), "Claude Opus 4")
        self.assertEqual(delegate_yield.model_of_id("claude-opus-4-1-20250805"), "Claude Opus 4.1")
        self.assertEqual(delegate_yield.model_of_id("claude-haiku-4-5"), "Claude Haiku 4.5")
        self.assertEqual(delegate_yield.model_of_id("claude-haiku-4-10"), "Claude Haiku 4.10")

    def test_deepseek_spelling_variants_parse_lane_and_model_version(self):
        cases = [
            ("deepseek-v4.1-flash <noreply@opencode.ai>", ("DeepSeek", "DeepSeek V4.1 Flash")),
            ("DeepSeek V4.1 Flash <noreply@deepseek.com>", ("DeepSeek", "DeepSeek V4.1 Flash")),
            ("DeepSeek v4.1 Flash <noreply@deepseek.com>", ("DeepSeek", "DeepSeek V4.1 Flash")),
            ("opencode-go/deepseek-v4.1-flash <noreply@opencode.ai>", ("DeepSeek", "DeepSeek V4.1 Flash")),
            ("DeepSeek <noreply@deepseek.com>", ("DeepSeek", "DeepSeek")),
        ]
        for trailer, expected in cases:
            with self.subTest(trailer=trailer):
                self.assertEqual(delegate_yield.attribution_of_coauthors(trailer), expected)
        self.assertEqual(delegate_yield.attribution_of_text("deepseek-v4.1-flash"), ("DeepSeek", "DeepSeek V4.1 Flash"))
        self.assertEqual(delegate_yield.model_of_id("deepseek-v4.2-flash"), "DeepSeek V4.2 Flash")

    def test_provider_prefixed_subq_ids_stay_subq(self):
        for mid, model in (("opencode/subq-savant-1.4-free", "SubQ Savant 1.4"),
                           ("opencode-go/subq-savant-1.5-free", "SubQ Savant 1.5")):
            with self.subTest(mid=mid):
                self.assertEqual(delegate_yield.attribution_of_text(mid), ("SubQ", model))
                self.assertEqual(delegate_yield.attribution_of_coauthors(mid + " <noreply@subq.ai>"), ("SubQ", model))

    def test_bare_claude_trailer_keeps_model_versions_apart(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "routing.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"lanes": {name: {"model": "claudeapi/" + mid, "trailer": "Claude <noreply@anthropic.com>"}
                                     for name, mid in (("apiopus", "claude-opus-5-6"), ("apihaiku", "claude-haiku-5-5"))}}, fh)
            with mock.patch.dict(os.environ, {"SWARM_ROUTING": path}):
                self.assertEqual(delegate_yield.model_of_id("claude-opus-5-6"), "Claude Opus 5.6")
                self.assertEqual(delegate_yield.model_of_id("claudeapi/claude-haiku-5-5"), "Claude Haiku 5.5")

    def test_routing_trailer_by_model_supplies_canonical_spellings(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "routing.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"lanes": {"devin": {"model": "swe-9-1-max", "trailer_by_model": {
                    "swe-9-1": "Devin SWE 9.1 <noreply@cognition.ai>",
                    "swe-9-1-max": "Devin SWE 9.1 Max <noreply@cognition.ai>"}}}}, fh)
            with mock.patch.dict(os.environ, {"SWARM_ROUTING": path}):
                self.assertEqual(delegate_yield.routing_aliases()["swe-9-1-max"], "Devin SWE 9.1 Max")
                self.assertEqual(delegate_yield.model_of_id("swe-9-1-max"), "Devin SWE 9.1 Max")
                self.assertEqual(delegate_yield.attribution_of_coauthors("Devin SWE 9.1 Max <noreply@cognition.ai>"),
                                 ("Devin", "Devin SWE 9.1 Max"))

                self.assertEqual(delegate_yield.attribution_of_coauthors("swe-9-1-max <noreply@cognition.ai>"),
                                 ("Devin", "Devin SWE 9.1 Max"))
                self.assertEqual(delegate_yield.attribution_of_text("swe-9-1-max"), ("Devin", "Devin SWE 9.1 Max"))
                self.assertEqual(delegate_yield.attribution_of_text("deepseek-v4.1-flash-free")[0], "DeepSeek free")

    def test_unattributed_table_shows_weekly_share(self):
        out = delegate_yield.unattributed_table([
            {"week": "2026-12-14", "swarm_commits": 100, "unattributed_swarm_commits": 4, "unattributed_share": 4.0}])
        self.assertIn("2026-12-14", out)
        self.assertIn("Unattributed share", out)
        self.assertIn("4.0%", out)

    def test_table_escapes_model_and_lane_html(self):
        lane, model = delegate_yield.attribution_of_coauthors("DeepSeek <img src=x onerror=alert(1)//")
        self.assertEqual(lane, "DeepSeek")
        out = delegate_yield.table(["Lane", "Model"], [[lane, model]])
        self.assertNotIn("<img", out)
        self.assertIn("&lt;img src=x onerror=alert(1)//", out)

    def test_weekly_rows_break_on_model_version(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "commits.csv")
            r1, r2 = commit_row("a1", "2026-12-14", 1, 0), commit_row("a2", "2026-12-15", 1, 0)
            r1["coauthors"], r2["coauthors"] = "DeepSeek V4.1 Flash", "DeepSeek V4.2 Next"
            r3 = commit_row("a3", "2026-12-21", 1, 0, files=500)  # bulk commit: landed, no code lines
            r3["coauthors"] = "DeepSeek V4.1 Flash"
            write_commits(path, [r1, r2, r3])
            acc = defaultdict(delegate_yield.blank)
            self.assertEqual(delegate_yield.commits_into(acc, path, {}, {}), 0)
            self.assertEqual(acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")]["produced"], 1)
            self.assertEqual(acc[("DeepSeek", "DeepSeek V4.2 Next", "2026-12-14")]["produced"], 1)
            self.assertEqual((acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")]["code_added"],
                              acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-21")]["code_added"]), (1, 0))
            row = delegate_yield.finish_row("DeepSeek", "2026-12-14", acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")], "DeepSeek V4.1 Flash")
            self.assertEqual((row["lane"], row["model"], row["code_added"]), ("DeepSeek", "DeepSeek V4.1 Flash", 1))
            self.assertIn("model", delegate_yield.COLS)
            self.assertIn("code_added", delegate_yield.COLS)

    def test_provider_prefixed_trailer_joins_model_week(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "commits.csv")
            r1, r2 = commit_row("b1", "2026-12-14", 1, 0), commit_row("b2", "2026-12-15", 1, 0)
            r1["coauthors"], r2["coauthors"] = "DeepSeek V4.1 Flash", "opencode-go/deepseek-v4.1-flash"
            write_commits(path, [r1, r2])
            acc = defaultdict(delegate_yield.blank)
            delegate_yield.commits_into(acc, path, {}, {})
            self.assertEqual(acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")]["produced"], 2)
            self.assertEqual(sum(a["produced"] for (lane, _m, _w), a in acc.items() if lane == "DeepSeek"), 2)

    def test_zero_commit_run_does_not_claim_base_sha(self):
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, "STATUS.tsv"), "w"):
                pass
            acc, id_lane, branch_lane, sha_lane = defaultdict(delegate_yield.blank), {}, {}, {}
            zero = [["03:38Z", "savant", "hunt-x", "fail rc=124", "commits=0 sha=12f4477 dirty=2", "1802s", "hunt-x.savant.log"]]
            made = [["03:20Z", "deepseek", "fix-x", "ok", "commits=1 sha=deadbeef dirty=0", "5s", "fix-x.deepseek.log"]]
            with mock.patch.object(delegate_yield, "SWARM", t):
                delegate_yield.swarm_ledger(acc, zero, id_lane, branch_lane, sha_lane)
                self.assertNotIn("12f4477", sha_lane)
                delegate_yield.swarm_ledger(acc, made, id_lane, branch_lane, sha_lane)
                self.assertEqual(sha_lane["deadbeef"], "DeepSeek")

    def test_swarm_commits_applies_parallel_results_in_status_order(self):
        with tempfile.TemporaryDirectory() as t:
            for name in ("a", "b"):
                os.makedirs(os.path.join(t, "work", name))
            status = [["20:00Z", "deepseek", "a", "ok", "commits=1 sha=1111111", "1s", "a.log"],
                      ["20:01Z", "devin", "b", "ok", "commits=1 sha=2222222", "1s", "b.log"]]
            full = "abcd1234abcd1234abcd1234abcd1234abcd1234"
            calls = []
            def fake_run(*args, **kwargs):
                calls.append(args)
                return subprocess.CompletedProcess(args[0], 0, stdout=full + "\n", stderr="")
            sha_lane, sha_model = {}, {}
            with mock.patch.object(delegate_yield, "SWARM", t), mock.patch.object(delegate_yield.subprocess, "run", side_effect=fake_run):
                delegate_yield.swarm_commits(status, sha_lane, sha_model)
            self.assertEqual(len(calls), 2)
            self.assertEqual(sha_lane[full[:12]], "Devin")  # the later STATUS row wins, exactly as the serial walk did

    def test_short_receipt_sha_matches_only_a_unique_commit_prefix(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "commits.csv")
            rows = [commit_row("abc1234aaaaa", "2026-12-15", 1, 0),
                    commit_row("abc1234bbbbb", "2026-12-15", 1, 0),
                    commit_row("def4567ccccc", "2026-12-15", 1, 0)]
            write_commits(path, rows)
            acc = defaultdict(delegate_yield.blank)
            total = delegate_yield.commits_into(acc, path,
                                                {"abc1234": "Grok", "def4567": "Devin"},
                                                {"abc1234": "Grok", "def4567": "Devin SWE 2.1 Max"})
            self.assertEqual(total, 2)  # abc1234 names two commits, so it is not evidence for either one
            self.assertEqual(acc[("Devin", "Devin SWE 2.1 Max", "2026-12-14")]["produced"], 1)
            self.assertEqual(acc[("Grok", "Grok", "2026-12-14")]["produced"], 0)

    def test_swarm_unattributed_weekly_ledger_first_and_trailer_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "commits.csv")
            rows = []
            for sha, day, co, author in [
                ("111111111111", "2026-12-08", "DeepSeek V4.1 Flash", "chimera"),
                ("222222222222", "2026-12-08", "Chimera|Claude", "chimera"),
                ("333333333333", "2026-12-09", "", "chimera"),
                ("444444444444", "2026-12-09", "", "chimera"),
                ("555555555555", "2026-12-09", "", "Devin"),
            ]:
                r = commit_row(sha, day, 1, 0)
                r["coauthors"] = co; r["author"] = author
                rows.append(r)
            write_commits(path, rows)
            acc = defaultdict(delegate_yield.blank)
            sha_lane = {"111111111111": "Grok", "222222222222": "Devin"}
            sha_model = {"111111111111": "Grok", "222222222222": "Devin SWE 2.1 Max"}
            weekly = {}
            total = delegate_yield.commits_into(acc, path, sha_lane, sha_model,
                                                swarm_shas={"111111111111", "222222222222", "333333333333", "555555555555"}, unattributed_weeks=weekly)
            self.assertEqual(total, 2)  # 3333 on a swarm branch and 4444 off one, neither attributed (5555 is read from its author)
            self.assertEqual(acc[("Grok", "Grok", "2026-12-07")]["produced"], 1)  # the swarm ledger sha beats a copied trailer
            self.assertEqual(acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-07")]["produced"], 0)
            self.assertEqual(acc[("Devin", "Devin SWE 2.1 Max", "2026-12-07")]["produced"], 1)  # a messy trailer never overrides the ledger sha
            self.assertEqual(weekly, {"2026-12-07": {"swarm_commits": 4, "unattributed_commits": 2}})  # an author name alone is not a signature

    def test_pr_list_cache_requeries_overlap_and_survives_failure(self):
        old = {"number": 1, "mergedAt": "2026-12-01T00:00:00Z", "headRefName": "lane/old-swarm"}
        new = {"number": 2, "mergedAt": "2026-12-10T00:00:00Z", "headRefName": "lane/new-swarm"}
        entry = {"fetched_at": "2026-12-10T12:00:00Z", "prs": {"1": old}}
        calls = []
        def fake_run(*args, **kwargs):
            calls.append(args[0])
            return subprocess.CompletedProcess(args[0], 0, stdout=json.dumps([new]), stderr="")
        with mock.patch.object(delegate_yield.subprocess, "run", side_effect=fake_run):
            visible, merged = delegate_yield._search_merged_prs("octo/repo", entry)
        self.assertIn("merged:>=2026-12-03", calls[0])  # seven days overlap, not the whole history again
        self.assertEqual({p["number"] for p in visible}, {1, 2})
        self.assertEqual(merged["1"], old)
        self.assertEqual(merged["2"], new)
        warm = {"fetched_at": "2026-12-10T12:00:00Z", "prs": merged}
        def failed_run(*args, **kwargs):
            return subprocess.CompletedProcess(args[0], 1, stdout="", stderr="rate limited")
        with mock.patch.object(delegate_yield.subprocess, "run", side_effect=failed_run):
            visible, merged_after_failure = delegate_yield._search_merged_prs("octo/repo", warm)
        self.assertEqual({p["number"] for p in visible}, {1, 2})
        self.assertIsNone(merged_after_failure)

    def test_merged_pr_commits_count_as_landed_when_lane_is_known(self):
        with tempfile.TemporaryDirectory() as t:
            commits, handoff, home = (os.path.join(t, n) for n in ("commits.csv", "handoff", "home"))
            os.mkdir(handoff); os.makedirs(os.path.join(home, ".cache"))
            full = "abcdef1234567890abcdef1234567890abcdef12"
            row = commit_row(full, "2026-12-15", 7, 0, on_main=0)
            row["coauthors"] = "DeepSeek V4.1 Flash"
            write_commits(commits, [row])
            with open(os.path.join(handoff, "commits_by_project.csv"), "w", newline="") as fh:
                csv.writer(fh).writerows([["project", "github_repo"], ["p", "octo/repo"]])
            pr = {"number": 1, "mergedAt": "2026-12-15T00:00:00Z", "headRefName": "lane/task-swarm", "headRefOid": full}
            api = [{"sha": full, "commit": {"message": "work", "author": {"name": "chimera", "email": "c@x"}}}]
            def fake_run(cmd, *args, **kwargs):
                payload = [pr] if cmd[:3] == ["gh", "pr", "list"] else api
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
            acc, sha_lane, sha_model = defaultdict(delegate_yield.blank), {}, {}
            with mock.patch.object(delegate_yield, "HOME", home), mock.patch.object(delegate_yield.subprocess, "run", side_effect=fake_run):
                delegate_yield.prs_into(acc, commits, handoff, {"task": "DeepSeek"}, {}, sha_lane, sha_model)
                delegate_yield.commits_into(acc, commits, sha_lane, sha_model, swarm_shas=set())
            got = acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")]
            self.assertEqual((got["produced"], got["landed"], got["quality"]), (1, 1, 1))
            self.assertEqual(acc[("DeepSeek", "", "2026-12-14")]["prs"], 1)
            self.assertIn(full[:12], sha_lane["_pr_landed"])

    def test_swarm_branch_shas_from_lane_swarm_refs(self):
        with tempfile.TemporaryDirectory() as t:
            repo = os.path.join(t, "repo")
            os.mkdir(repo)
            git(repo, "init", "-q", "-b", "main")
            open(os.path.join(repo, "a.txt"), "w").write("a\n")
            git(repo, "add", "."); git(repo, "commit", "-q", "-m", "base")
            base_sha = git(repo, "rev-parse", "HEAD")[:12]
            git(repo, "checkout", "-q", "-b", "lane/demo-swarm")
            open(os.path.join(repo, "b.txt"), "w").write("b\n")
            git(repo, "add", "."); git(repo, "commit", "-q", "-m", "branch work")
            branch_sha = git(repo, "rev-parse", "HEAD")[:12]
            git(repo, "checkout", "-q", "main")
            git(repo, "merge", "-q", "--no-ff", "-m", "merge demo", "lane/demo-swarm")
            git(repo, "checkout", "-q", "-b", "lane/other-swarm")
            open(os.path.join(repo, "c.txt"), "w").write("c\n")
            git(repo, "add", "."); git(repo, "commit", "-q", "-m", "other work")
            other_sha = git(repo, "rev-parse", "HEAD")[:12]
            got = delegate_yield.swarm_branch_shas(os.path.join(t, "no-swarm"), repo=repo)
            self.assertIn(branch_sha, got)  # merged lane work is found through the merge's second parent
            self.assertIn(other_sha, got)   # unmerged lanes with the same exclusion are one rev-list job
            self.assertNotIn(base_sha, got)

    def test_swarm_branch_shas_refuses_worktree_gitfile_behind_symlinked_work_dir(self):
        with tempfile.TemporaryDirectory() as t:
            repo = os.path.join(t, "outside", "repo")
            os.makedirs(repo)
            git(repo, "init", "-q", "-b", "main")
            open(os.path.join(repo, "a.txt"), "w").write("a\n")
            git(repo, "add", "."); git(repo, "commit", "-q", "-m", "base")
            git(repo, "checkout", "-q", "-b", "lane/demo-swarm")
            open(os.path.join(repo, "b.txt"), "w").write("b\n")
            git(repo, "add", "."); git(repo, "commit", "-q", "-m", "branch work")
            work = os.path.join(t, "outside", "work")
            os.makedirs(os.path.join(work, "job"))
            with open(os.path.join(work, "job", ".git"), "w") as fh:
                fh.write(f"gitdir: {repo}/.git/worktrees/job\n")
            os.makedirs(os.path.join(repo, ".git", "worktrees", "job"))
            swarm = os.path.join(t, "swarm"); os.mkdir(swarm)
            os.symlink(work, os.path.join(swarm, "work"), target_is_directory=True)
            self.assertEqual(delegate_yield.swarm_branch_shas(swarm), set())

    def test_unattributed_share_check_pass_and_fail(self):
        cols = ["lane", "model", "week", "swarm_commits", "unattributed_swarm_commits", "unattributed_share"]
        def fixture(path, prior_u, latest_u):
            rows = [
                {"lane": "Unattributed", "model": "", "week": "2026-12-07", "swarm_commits": "100",
                 "unattributed_swarm_commits": str(prior_u), "unattributed_share": str(prior_u)},
                {"lane": "Unattributed", "model": "", "week": "2026-12-14", "swarm_commits": "100",
                 "unattributed_swarm_commits": str(latest_u), "unattributed_share": str(latest_u)},
            ]
            with open(path, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
        now = datetime.datetime(2026, 12, 21, tzinfo=datetime.timezone.utc)  # 12-14 is the latest complete week
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "delegate_yield.csv")
            fixture(path, 0, 4)  # below 5%
            self.assertEqual(validate_daily.check_unattributed_file(path, now=now), [])
            fixture(path, 4, 8)  # over 5%, but rose only 4 points
            self.assertEqual(validate_daily.check_unattributed_file(path, now=now), [])
            fixture(path, 2, 9)  # over 5% and rose 7 points
            errs = validate_daily.check_unattributed_file(path, now=now)
            self.assertEqual(len(errs), 1)
            self.assertIn("2026-12-14", errs[0])
            with open(path, "w", newline="") as fh:  # the old schema must fail, not pass silently
                fh.write("lane,model,week,calls\nDeepSeek,,2026-12-14,3\n")
            self.assertIn("lacks", validate_daily.check_unattributed_file(path, now=now)[0])

    def test_unattributed_share_check_needs_the_week_before(self):
        cols = ["lane", "model", "week", "swarm_commits", "unattributed_swarm_commits"]
        now = datetime.datetime(2026, 12, 21, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "delegate_yield.csv")
            rows = [{"lane": "Unattributed", "model": "", "week": "2026-12-14", "swarm_commits": "200",
                     "unattributed_swarm_commits": "13"}]
            with open(path, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
            self.assertEqual(validate_daily.check_unattributed_file(path, now=now), [])
            rows.append({"lane": "Unattributed", "model": "", "week": "2026-12-07", "swarm_commits": "100",
                         "unattributed_swarm_commits": "0"})
            with open(path, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
            errs = validate_daily.check_unattributed_file(path, now=now)
            self.assertTrue(any("2026-12-14" in e for e in errs), errs)

    def test_test_and_format_only_split(self):
        r = commit_row("a", "2026-10-01", 0, 0)
        r["added_test"] = r["removed_test"] = "4"
        self.assertEqual(delegate_yield.classify_commit(r), "test")
        r = commit_row("b", "2026-10-01", 0, 0); r["added_src"] = "7"; r["subject"] = "style(core): reformat imports"
        self.assertEqual(delegate_yield.classify_commit(r), "format")
        r = commit_row("c", "2026-10-01", 3, 1); r["subject"] = "fix: handle whitespace in input"
        self.assertEqual(delegate_yield.classify_commit(r), "")

    def test_ratios_rank_and_flag(self):
        a = delegate_yield.blank()
        a.update(tokens=1000, tokens_known=True, quality=4, landed=5, not_quality=1, prs=2, runs=4, runs_with_commit=3, branches=3, branches_landed=2)
        r = delegate_yield.finish_row("DeepSeek", "total", a)
        self.assertEqual((r["tokens_per_landed_commit"], r["tokens_per_merged_pr"]), (250, 500))
        self.assertEqual((r["share_runs_with_commit"], r["share_branches_landed"]), (75.0, 66.7))
        z = delegate_yield.blank(); z.update(tokens=2_000_000, tokens_known=True, runs=2)
        f = delegate_yield.finish_row("Gemini", "2026-12-14", z)
        self.assertEqual(f["flag"], "HIGH TOKENS, NO LANDED WORK")
        self.assertEqual((f["share_runs_with_commit"], f["share_branches_landed"]), (0.0, 0.0))

    def test_calls_total_is_the_sum_of_row_calls(self):
        with_calls, with_runs = delegate_yield.blank(), delegate_yield.blank()
        with_calls.update(calls=5); with_runs.update(runs=2)  # no token data: the row shows its runs as calls
        total = delegate_yield.blank()
        for part in (with_calls, with_runs): delegate_yield.merge_into(total, part)
        row_calls = [delegate_yield.finish_row(lane, "total", a)["calls"] for lane, a in (("A", with_calls), ("B", with_runs))]
        self.assertEqual(delegate_yield.finish_row("All lanes", "total", total)["calls"], sum(row_calls))

    def test_direct_subq_runs_count_for_subq(self):
        with tempfile.TemporaryDirectory() as t:
            open(os.path.join(t, "STATUS.tsv"), "w").write("h\n")
            status = [["20:00Z", "subq", "rv-task", "ok", "commits=1 sha=abcdef0", "1s", "rv-task.subq.log"]]
            acc, id_lane, branch_lane, sha_lane = defaultdict(delegate_yield.blank), {}, {}, {}
            with mock.patch.object(delegate_yield, "SWARM", t):
                delegate_yield.swarm_ledger(acc, status, id_lane, branch_lane, sha_lane)
                delegate_yield.swarm_commits(status, sha_lane)
            day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
            a = acc[("SubQ", "", delegate_yield.week_of(day))]
            self.assertEqual((a["runs"], a["branches"]), (1, 1))
            self.assertEqual(sha_lane.get("abcdef0"), "SubQ")


class LaneBench(unittest.TestCase):
    TSV = """kind\tlane\tstarts\tsuccess\tnochange_pct\ttimeouts\tfails\tquota\tdone_pct\tcommit_pct\tlanded\tmedian_s\tp90_s
rv\tdeepseek\t99\t1\t0\t1\t1\t0\t33\t-\t-\t1\t1
work\tdeepseek\t10\t8\t0\t1\t1\t0\t80\t80\t4\t600\t900
work\tdevin\t10\t2\t0\t0\t8\t0\t20\t50\t1\t120\t200
work\tsavant\t10\t6\t0\t1\t1\t0\t75\t50\t2\t300\t400
work\tsavantgo\t10\t4\t0\t2\t1\t0\t57\t50\t1\t600\t700
work\tsubq\t10\t5\t0\t3\t1\t0\t56\t50\t1\t900\t1000
work\tgrok\t10\t0\t0\t0\t0\t10\t-\t-\t0\t-\t-
work\tfree\t10\t0\t0\t5\t0\t0\t0\t-\t0\t-\t-
work\thy4free\t5\t0\t0\t2\t0\t0\t0\t-\t0\t-\t-
work\tmimofree\t5\t0\t0\t1\t0\t0\t0\t-\t0\t-\t-
"""
    FIELDS = ["lane", "model", "week", "calls", "runs", "tokens", "cost_usd", "commits_produced",
              "commits_landed", "test_or_format_only", "quality_landed", "prs_merged", "no_commit_runs",
              "share_runs_with_commit", "share_branches_landed", "tokens_per_landed_commit",
              "tokens_per_merged_pr", "flag", "rank"]

    def row(self, lane, week, calls=0, runs=0, tokens="", landed=0, prs=0, model="m1"):
        r = dict.fromkeys(self.FIELDS, "")
        r.update(lane=lane, model=model, week=week, calls=str(calls), runs=str(runs),
                 commits_produced=str(landed), commits_landed=str(landed), quality_landed=str(landed), prs_merged=str(prs))
        if tokens != "":
            r["tokens"] = str(tokens)
        return r

    def render(self, with_model):
        t = tempfile.mkdtemp()
        tsv, md, dy, daily = (os.path.join(t, n) for n in ("LANE_BENCH.tsv", "LANE_BENCH.md", "delegate_yield.csv", "daily.csv"))
        out_html, out_json = (os.path.join(t, n) for n in ("lane_bench.html", "lane_bench.json"))
        open(tsv, "w", encoding="utf-8").write(self.TSV)
        open(md, "w", encoding="utf-8").write("# Lane benchmark\n\nas of 2026-12-17 02:40Z; source test.\n")
        rows = [
            self.row("DeepSeek", "total", calls=8, runs=4, tokens=400, landed=1, prs=2, model="a"),
            self.row("DeepSeek", "total", calls=12, runs=6, tokens=600, landed=3, prs=3, model="b"),
            self.row("DeepSeek", "2026-12-07"), self.row("DeepSeek", "2026-12-14", calls=20, runs=10, tokens=1000, landed=4),
            self.row("SubQ", "total", calls=5, runs=4, tokens=800, landed=2, prs=1),
            self.row("SubQ", "2026-12-14", calls=5, runs=4, tokens=800, landed=2),
            self.row("Devin", "total", calls=3, runs=2, tokens=600, landed=1, prs=1),
            self.row("Devin", "2026-05-18", calls=3, runs=0),
            self.row("Claude Haiku", "total", calls=1, runs=2, tokens=100, landed=1),
            self.row("Claude Sonnet", "total", calls=2, runs=3, tokens=200, landed=1),
            self.row("Claude Opus", "total", calls=3, runs=0, tokens=300, landed=0),
            self.row("Claude Fable", "total", calls=4, runs=1, tokens=400, landed=2),
            self.row("Claude Sonnet", "2026-07-06", calls=1), self.row("Claude Opus", "2026-08-24", calls=1),
            self.row("Claude Fable", "2026-09-21", calls=1), self.row("Claude Haiku", "2026-09-28", calls=1),
            self.row("Codex", "total", calls=100, tokens=99999, landed=50, prs=9),
            self.row("Codex", "2026-12-07", calls=40, prs=2), self.row("Codex", "2026-12-14", calls=60, prs=1),
            self.row("Gemini", "total", calls=40, landed=10, prs=2),
            self.row("Gemini", "2026-11-23", calls=10, landed=1),
            self.row("Gemini", "2026-12-07", calls=15, landed=2, prs=1),
            self.row("Gemini", "2026-12-14", calls=25, landed=3, prs=1),
            self.row("DeepSeek free", "total", calls=5, runs=2, tokens=50, landed=0),
            self.row("HY4 free", "total", calls=4, runs=1, tokens=40, landed=0),
            self.row("MiMo free", "total", calls=3, runs=1, tokens=30, landed=0),
            self.row("DeepSeek free", "2026-12-14", calls=5, runs=2, tokens=50),
            self.row("HY4 free", "2026-12-14", calls=4, runs=1, tokens=40),
            self.row("MiMo free", "2026-12-14", calls=3, runs=1, tokens=30),
        ]
        fields = [f for f in self.FIELDS if with_model or f != "model"]
        with open(dy, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n"); w.writeheader()
            for r in rows:
                w.writerow({k: r[k] for k in fields})
        open(daily, "w", encoding="utf-8").write(
            "date,commits_landed_codex,tokens_codex\n"
            "2026-12-11,10,9999\n2026-12-12,1,100\n2026-12-13,0,0\n2026-12-14,2,200\n2026-12-15,5,5000\n")
        with mock.patch.object(lane_bench.sys, "argv", ["lane_bench.py", tsv, dy, daily, out_html, out_json]):
            lane_bench.main()
        return open(out_html, encoding="utf-8").read(), json.load(open(out_json, encoding="utf-8"))

    def test_malformed_numeric_cells_stop_the_build(self):
        with tempfile.TemporaryDirectory() as t:
            tsv = os.path.join(t, "LANE_BENCH.tsv")
            with open(tsv, "w", encoding="utf-8") as fh:
                fh.write(self.TSV.replace("work\tdevin\t10\t2\t0\t0\t8\t0\t20\t50\t1\t120", "work\tdevin\t10\t2\t0\t0\t8\t0\t20\t50\t1\tbad"))
            with self.assertRaisesRegex(ValueError, "median_s is not a number"):
                lane_bench.read_work(tsv)
            with self.assertRaisesRegex(ValueError, "not a number"):
                lane_bench.num("oops")

    def test_missing_success_column_stops_the_build(self):
        with tempfile.TemporaryDirectory() as t:
            tsv = os.path.join(t, "LANE_BENCH.tsv")
            with open(tsv, "w", encoding="utf-8") as fh:
                fh.write(self.TSV.replace("\tsuccess\t", "\tok\t", 1))
            with self.assertRaisesRegex(ValueError, "lacks success"):
                lane_bench.read_work(tsv)

    def test_provider_rows_savant_merge_na_and_zero_output(self):
        pages = []
        for with_model in (True, False):
            page, data = self.render(with_model)
            pages.append((page, data))
            self.assertEqual(page.count("<table"), 1)
            for expected in (
                "<td>Codex</td><td>2026-12-12 to 2026-12-14</td><td>100</td><td>n/a</td><td>300</td><td>3</td><td>100</td><td>n/a</td>",
                "<td>Gemini</td><td>2026-12-12 to 2026-12-14</td><td>40</td><td>n/a</td><td>n/a</td><td>5</td><td>n/a</td><td>n/a</td>",
                "<td>DeepSeek</td><td>2026-12-14</td><td>10</td><td>80.0</td><td>1,000</td><td>4</td><td>250</td><td>10.0</td>",
                "<td>Savant</td><td>2026-12-14</td><td>4</td><td>62.5</td><td>800</td><td>2</td><td>400</td><td>10.0</td>",
                "<td>Devin</td><td>2026-05-18</td><td>2</td><td>20.0</td><td>600</td><td>1</td><td>600</td><td>2.0</td>",
                "<td>Claude</td><td>2026-07-06</td><td>6</td><td>n/a</td><td>1,000</td><td>4</td><td>250</td><td>n/a</td>",
            ):
                self.assertIn(expected, page)
            self.assertNotIn("<td>OpenCode free</td>", page)
            self.assertNotIn("Grok", page)
            self.assertIn("As of 2026-12-17 02:40Z. Ok rate = ok / (ok + timeouts + fails). Rows run from each provider's own first use to now.", page)
            self.assertIn("median of the three lane medians", page)
            # the caption must not name the run lanes: their ids are also bus sender names (public leak scan)
            self.assertIn("Savant's median run is the median of the three lane medians, not starts-weighted.", page)
            self.assertIn("whole-lane", page)
            self.assertIn("Sat-Sun 12-12/12-13", page)
            by_name = {r["provider"]: r for r in data["rows"]}
            self.assertEqual(list(by_name), ["Codex", "Gemini", "DeepSeek", "Savant", "Devin", "Claude"])
            self.assertEqual(by_name["Savant"]["ok_rate_pct"], 62.5)
            self.assertIsNone(by_name["Gemini"]["tokens"])
            self.assertIsNone(by_name["Codex"]["median_run_min"])
            self.assertEqual(by_name["Codex"]["window"], "2026-12-12 to 2026-12-14")
        self.assertEqual(pages[0][0], pages[1][0])
        self.assertEqual(pages[0][1], pages[1][1])

    def test_non_numeric_median_stops_the_build(self):
        with tempfile.TemporaryDirectory() as t:
            tsv = os.path.join(t, "LANE_BENCH.tsv")
            for bad in ("abc", "12O"):
                with open(tsv, "w", encoding="utf-8") as fh:
                    fh.write(self.TSV.replace("\tsavant\t10\t6\t0\t1\t1\t0\t75\t50\t2\t300\t400", "\tsavant\t10\t6\t0\t1\t1\t0\t75\t50\t2\t" + bad + "\t400"))
                with self.assertRaisesRegex(ValueError, "median_s is not a number"):
                    lane_bench.read_work(tsv)


if __name__ == "__main__":
    unittest.main()
