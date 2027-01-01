import csv
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.path.join(os.path.dirname(HERE), "scripts", "token-usage")
sys.path.insert(0, TOKEN)
sys.path.insert(0, os.path.dirname(TOKEN))
import delegate_yield  # noqa: E402
import commit_sweep  # noqa: E402


def commit_row(sha, day, added_src=1, on_main=1, coauthors="", author="chimera"):
    r = dict.fromkeys(["sha", "project", "date_utc", "author", "scope", "tools_scoped", "is_merge", "files",
                       "binary_files", "on_main", "subject", "coauthors"], "")
    r.update(sha=sha, project="p", date_utc=day, author=author, scope="operator", is_merge="False", files="1",
             binary_files="0", on_main=str(on_main), subject="s", coauthors=coauthors)
    for c in commit_sweep.CATS:
        r["added_" + c] = r["removed_" + c] = "0"
    r["added_src"] = str(added_src)
    return r


def write_commits(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


class DelegateYieldPass(unittest.TestCase):
    def test_devin_duplicate_message_across_sessions_counted_once(self):
        with tempfile.TemporaryDirectory() as t:
            db = os.path.join(t, "sessions.db")
            con = sqlite3.connect(db)
            con.execute("create table sessions(id text, created_at integer, metadata text, model text)")
            con.execute("create table message_nodes(session_id text, chat_message text)")
            ts = int(datetime.datetime(2026, 12, 15, 12, tzinfo=datetime.timezone.utc).timestamp())
            msg = {"message_id": "m1", "metadata": {"metrics": {
                "input_tokens": 7, "output_tokens": 3, "cache_read_tokens": 5, "cache_creation_tokens": 1}}}
            for sid in ("s1", "s2"):
                con.execute("insert into sessions values(?,?,?,?)", (sid, ts, "{}", "swe-2-1-max"))
                con.execute("insert into message_nodes values(?,?)", (sid, json.dumps(msg)))
            con.commit(); con.close()
            acc = defaultdict(delegate_yield.blank)
            delegate_yield.devin_tokens(acc, db, bucket=lambda d: d, by_model=True)
            a = acc[("Devin", "Devin SWE 2.1 Max", "2026-12-15")]
            self.assertEqual(a["tokens"], 16)
            self.assertEqual(a["calls"], 2)

    def test_duplicate_commit_row_sha_counted_once(self):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, "commits.csv")
            row = commit_row("abc123456789", "2026-12-15", coauthors="DeepSeek V4.1 Flash")
            write_commits(path, [row, dict(row)])
            acc = defaultdict(delegate_yield.blank)
            delegate_yield.commits_into(acc, path, {}, {})
            a = acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")]
            self.assertEqual((a["produced"], a["landed"], a["quality"]), (1, 1, 1))

    def test_deepseek_counts_every_provider_and_cloud_box_once(self):
        flash = ("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-21")
        ts = int(datetime.datetime(2026, 12, 21, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)
        with tempfile.TemporaryDirectory() as t:
            host, queue = os.path.join(t, "opencode.db"), os.path.join(t, "telemetry.db")
            con = sqlite3.connect(host)
            con.execute("create table session(id text, model text, time_created integer, tokens_input integer, tokens_output integer, "
                        "tokens_reasoning integer, tokens_cache_read integer, tokens_cache_write integer, cost real)")
            for i, (prov, mid) in enumerate([
                    ("opencode-go", "deepseek-v4.1-flash"), ("opencode", "deepseek-v4.1-flash"), ("vercel", "deepseek/deepseek-v4.1-flash"),
                    ("fireworks", "accounts/fireworks/models/deepseek-v4p1-flash"), ("antseed", "deepseek-v4-1-flash"), ("fireworks", "auto"),
                    ("flyrouter", "deepseek-v4.1-flash-1214-free"), ("opencode", "nemotron-3.5-lightning-free")]):
                con.execute("insert into session values(?,?,?,10,0,0,0,0,0)", (f"ses_{i}", json.dumps({"providerID": prov, "id": mid}), ts))
            con.commit(); con.close()
            con = sqlite3.connect(queue)
            con.execute("create table jobs(model text, started text, ended text, where_run text, session_ids text, tok_in_fresh integer, "
                        "tok_output integer, tok_reasoning integer, tok_cache_read integer, tok_cache_write integer, cost_usd real)")
            for where, sid in (("box", None), ("box", "ses_0"), ("host", "ses_1"), ("host", None)):  # only the first is not in the host database
                con.execute("insert into jobs values('fireworks/auto','2026-12-21T01:00:00Z',null,?,?,1,2,3,4,5,null)", (where, sid))
            con.commit(); con.close()
            acc = defaultdict(delegate_yield.blank)
            delegate_yield.opencode_tokens(acc, host, by_model=True)
            delegate_yield.box_tokens(acc, queue, host, by_model=True)
        self.assertEqual({k: v["tokens"] for k, v in acc.items()}, {flash: 6 * 10 + 15, ("DeepSeek free", "DeepSeek V4.1 Flash Free", "2026-12-21"): 10})
        self.assertEqual(delegate_yield.attribution_of_coauthors("Fireworks Auto"), flash[:2])  # its commits land on the row its tokens do

    def test_vertex_claude_snapshot_ids_canonicalize(self):
        self.assertEqual(delegate_yield.model_of_id("claude-sonnet-4@20250514"), "Claude Sonnet 4")
        self.assertEqual(delegate_yield.model_of_id("vertex/claude-3-5-sonnet@20240620"), "Claude Sonnet 3.5")
        self.assertEqual(delegate_yield.attribution_of_text("vertex/claude-3-5-sonnet@20240620"),
                         ("Claude Sonnet", "Claude Sonnet 3.5"))

    def test_model_names_canonicalize(self):
        self.assertEqual(delegate_yield.model_of_id("subq-savant"), "SubQ Savant")
        self.assertEqual(delegate_yield.model_of_id("SubQ Savant 1.5 Free"), "SubQ Savant 1.5")
        self.assertEqual(delegate_yield.attribution_of_coauthors("SubQ Savant 1.5 Free <noreply@subq.ai>"),
                         ("SubQ", "SubQ Savant 1.5"))
        self.assertEqual(delegate_yield.attribution_of_text("GPT 6.3 Astra"), ("Codex", "GPT-6.3 Astra"))

    def test_day_boundaries_are_utc(self):
        self.assertEqual(delegate_yield.week_of("2026-12-20T23:30:00-05:00"), "2026-12-21")
        self.assertEqual(delegate_yield._pr_list_since({"fetched_at": "2026-12-10T23:00:00-05:00"}), "2026-12-04")
        with tempfile.TemporaryDirectory() as t:
            handoff, home = os.path.join(t, "handoff"), os.path.join(t, "home")
            os.mkdir(handoff); os.makedirs(os.path.join(home, ".gemini", "antigravity-cli"))
            with open(os.path.join(handoff, "claude_daily_dim.csv"), "w") as fh:
                fh.write("date,model,input,output,cache_creation,cache_read,records\n")
            with open(os.path.join(handoff, "codex_daily_corrected.csv"), "w") as fh:
                fh.write("date,own_tokens_corrected\n")
            db = os.path.join(home, ".gemini", "antigravity-cli", "conversation_summaries.db")
            con = sqlite3.connect(db)
            con.execute("create table conversation_summaries(last_modified_time text)")
            con.execute("insert into conversation_summaries values(?)", ("2026-12-20T23:30:00-05:00",))
            con.commit(); con.close()
            acc = defaultdict(delegate_yield.blank)
            with mock.patch.object(delegate_yield, "HOME", home):
                delegate_yield.daily_token_files(acc, handoff, by_model=True)
            self.assertEqual(acc[("Gemini", "Gemini", "2026-12-21")]["calls"], 1)
            self.assertNotIn(("Gemini", "Gemini", "2026-12-14"), acc)
            path = os.path.join(t, "commits.csv")
            write_commits(path, [dict(commit_row("abc123456789", "2026-05-23T23:30:00-05:00"),
                                      coauthors="DeepSeek V4.1 Flash")])
            acc = defaultdict(delegate_yield.blank)
            delegate_yield.commits_into(acc, path, {}, {})
            self.assertEqual(acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-05-18")]["produced"], 1)

    def test_pr_merged_at_offset_uses_utc_week(self):
        with tempfile.TemporaryDirectory() as t:
            commits, handoff, home = (os.path.join(t, n) for n in ("commits.csv", "handoff", "home"))
            os.mkdir(handoff); os.makedirs(os.path.join(home, ".cache"))
            write_commits(commits, [commit_row("abc123456789", "2026-12-15")])
            with open(os.path.join(handoff, "commits_by_project.csv"), "w", newline="") as fh:
                csv.writer(fh).writerows([["project", "github_repo"], ["p", "octo/repo"]])
            pr = {"number": 1, "mergedAt": "2026-12-20T23:30:00-05:00",
                  "headRefName": "lane/task-swarm", "headRefOid": ""}
            def fake_run(cmd, *args, **kwargs):
                payload = [pr] if cmd[:3] == ["gh", "pr", "list"] else []
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
            acc = defaultdict(delegate_yield.blank)
            with mock.patch.object(delegate_yield, "HOME", home), \
                    mock.patch.object(delegate_yield.subprocess, "run", side_effect=fake_run):
                delegate_yield.prs_into(acc, commits, handoff, {"task": "DeepSeek"}, {}, {})
            self.assertEqual(acc[("DeepSeek", "", "2026-12-21")]["prs"], 1)
            self.assertNotIn(("DeepSeek", "", "2026-12-14"), acc)

    def test_pr_caches_with_non_object_json_do_not_crash(self):
        with tempfile.TemporaryDirectory() as t:
            commits, handoff, home = (os.path.join(t, n) for n in ("commits.csv", "handoff", "home"))
            os.mkdir(handoff); os.makedirs(os.path.join(home, ".cache"))
            for name in ("delegate_yield_pr_list.json", "delegate_yield_pr_commits.json"):
                with open(os.path.join(home, ".cache", name), "w") as fh:
                    fh.write("[]")
            write_commits(commits, [commit_row("abcdef123456", "2026-12-15")])
            with open(os.path.join(handoff, "commits_by_project.csv"), "w", newline="") as fh:
                csv.writer(fh).writerows([["project", "github_repo"], ["p", "octo/repo"]])
            pr = {"number": 7, "mergedAt": "2026-12-16T00:00:00Z", "headRefName": "lane/task-swarm", "headRefOid": ""}
            commit = {"sha": "abcdef1234560000", "commit": {"message": "Co-Authored-By: DeepSeek V4.1 Flash <x@y>",
                                                             "author": {"name": "a", "email": "a@b"}}}
            def fake_run(cmd, *args, **kwargs):
                payload = [pr] if cmd[:3] == ["gh", "pr", "list"] else [commit]
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")
            acc = defaultdict(delegate_yield.blank)
            with mock.patch.object(delegate_yield, "HOME", home), \
                    mock.patch.object(delegate_yield.subprocess, "run", side_effect=fake_run):
                delegate_yield.prs_into(acc, commits, handoff, {}, {}, {})
            self.assertEqual(acc[("DeepSeek", "DeepSeek V4.1 Flash", "2026-12-14")]["prs"], 1)
            for name in ("delegate_yield_pr_list.json", "delegate_yield_pr_commits.json"):
                with open(os.path.join(home, ".cache", name), encoding="utf-8") as fh:
                    self.assertIsInstance(json.load(fh), dict)

    def test_missing_codex_sessions_is_unknown_not_zero(self):
        with tempfile.TemporaryDirectory() as t:
            handoff, home = os.path.join(t, "handoff"), os.path.join(t, "home")
            os.mkdir(handoff); os.mkdir(home)
            with open(os.path.join(handoff, "claude_daily_dim.csv"), "w") as fh:
                fh.write("date,model,input,output,cache_creation,cache_read,records\n")
            with open(os.path.join(handoff, "codex_daily_corrected.csv"), "w") as fh:
                fh.write("date,own_tokens_corrected\n2026-12-15,100\n")
            acc = defaultdict(delegate_yield.blank)
            with mock.patch.object(delegate_yield, "HOME", home):
                delegate_yield.daily_token_files(acc, handoff, by_model=True)
            row = delegate_yield.finish_row("Codex", "total", acc[("Codex", "Codex", "2026-12-14")], "Codex")
            self.assertEqual(row["tokens"], 100)
            self.assertIsNone(row["calls"])

    def test_zero_tokens_does_not_divide_by_zero_and_empty_rv_is_na(self):
        with tempfile.TemporaryDirectory() as t:
            home, swarm, handoff, repo = (os.path.join(t, n) for n in ("home", "swarm", "handoff", "repo"))
            os.makedirs(os.path.join(home, ".local", "share", "opencode"))
            os.makedirs(swarm); os.mkdir(handoff); os.mkdir(repo)
            open(os.path.join(swarm, "STATUS.tsv"), "w").close()
            with open(os.path.join(handoff, "claude_daily_dim.csv"), "w") as fh:
                fh.write("date,model,input,output,cache_creation,cache_read,records\n")
            with open(os.path.join(handoff, "codex_daily_corrected.csv"), "w") as fh:
                fh.write("date,own_tokens_corrected\n")
            commits = os.path.join(t, "commits.csv")
            write_commits(commits, [commit_row("abc123456789", "2026-12-15", coauthors="DeepSeek V4.1 Flash")])
            db = os.path.join(home, ".local", "share", "opencode", "opencode.db")
            con = sqlite3.connect(db)
            con.execute("create table session(model text, time_created integer, tokens_input integer, tokens_output integer, tokens_reasoning integer, tokens_cache_read integer, tokens_cache_write integer, cost real)")
            ts = int(datetime.datetime(2026, 12, 15, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)
            con.execute("insert into session values(?,?,?,?,?,?,?,?)",
                        (json.dumps({"providerID": "opencode-go", "id": "deepseek-v4.1-flash"}), ts, 0, 0, 0, 0, 0, 0))
            con.commit(); con.close()
            out_html, out_json, out_csv = (os.path.join(t, n) for n in ("o.html", "o.json", "o.csv"))
            argv = ["delegate_yield.py", out_html, out_json, out_csv, commits, handoff, repo]
            with mock.patch.object(delegate_yield, "HOME", home), \
                    mock.patch.object(delegate_yield, "SWARM", swarm), \
                    mock.patch.dict(os.environ, {"SWARM_ROUTING": os.path.join(t, "no-routing.json")}), \
                    mock.patch.object(delegate_yield.sys, "argv", argv):
                delegate_yield.main()
            page = open(out_html, encoding="utf-8").read()
            self.assertIn('<svg id="delegate-yield-chart"', page)
            self.assertIn("That is n/a of runs.", page)
            self.assertNotIn("That is 0% of runs.", page)
            # the figure divides by quality-landed commits, so the label must not say "landed"
            self.assertIn("<th>Tokens per quality-landed commit</th>", page)
            self.assertIn("tokens per quality-landed commit</title>", page)
            self.assertNotIn("okens per landed commit", page)

    def test_chart_value_labels_do_not_clip_at_phone_width(self):
        with tempfile.TemporaryDirectory() as t:
            home, swarm, handoff, repo = (os.path.join(t, n) for n in ("home", "swarm", "handoff", "repo"))
            os.makedirs(os.path.join(home, ".local", "share", "opencode"))
            os.makedirs(swarm); os.mkdir(handoff); os.mkdir(repo)
            open(os.path.join(swarm, "STATUS.tsv"), "w").close()
            with open(os.path.join(handoff, "claude_daily_dim.csv"), "w") as fh:
                fh.write("date,model,input,output,cache_creation,cache_read,records\n")
            with open(os.path.join(handoff, "codex_daily_corrected.csv"), "w") as fh:
                fh.write("date,own_tokens_corrected\n")
            commits = os.path.join(t, "commits.csv")
            write_commits(commits, [commit_row("abc123456789", "2026-12-15", coauthors="DeepSeek V4.1 Flash")])
            db = os.path.join(home, ".local", "share", "opencode", "opencode.db")
            con = sqlite3.connect(db)
            con.execute("create table session(model text, time_created integer, tokens_input integer, tokens_output integer, tokens_reasoning integer, tokens_cache_read integer, tokens_cache_write integer, cost real)")
            ts = int(datetime.datetime(2026, 12, 15, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)
            con.execute("insert into session values(?,?,?,?,?,?,?,?)",
                        (json.dumps({"providerID": "opencode-go", "id": "deepseek-v4.1-flash"}), ts, 1000, 0, 0, 0, 0, 0))
            con.commit(); con.close()
            out_html, out_json, out_csv = (os.path.join(t, n) for n in ("o.html", "o.json", "o.csv"))
            argv = ["delegate_yield.py", out_html, out_json, out_csv, commits, handoff, repo]
            with mock.patch.object(delegate_yield, "HOME", home), \
                    mock.patch.object(delegate_yield, "SWARM", swarm), \
                    mock.patch.dict(os.environ, {"SWARM_ROUTING": os.path.join(t, "no-routing.json")}), \
                    mock.patch.object(delegate_yield.sys, "argv", argv):
                delegate_yield.main()
            page = open(out_html, encoding="utf-8").read()
            svg = page[page.index('<svg id="delegate-yield-chart"'):page.index("</svg>") + 6]
            xs = [float(x) for x in re.findall(r'<rect[^>]*width="([\d.]+)%"', svg)]
            self.assertTrue(xs, "chart has bars")
            for x in xs:
                self.assertLessEqual(x, 65.0, f"bar width {x}% leaves no room for the value label on phones")

    def test_worktree_log_refuses_a_symlinked_worktree(self):
        with tempfile.TemporaryDirectory() as t:
            outside = os.path.join(t, "outside"); os.mkdir(outside)
            link = os.path.join(t, "job"); os.symlink(outside, link, target_is_directory=True)
            with mock.patch.object(delegate_yield.subprocess, "run") as run:
                self.assertEqual(delegate_yield._worktree_log((link, 5)), [])
                run.assert_not_called()

    def test_swarm_branch_shas_refuses_a_gitfile_pointing_into_another_repo(self):
        with tempfile.TemporaryDirectory() as t:
            def repo_with_lane(name):
                r = os.path.join(t, name)
                os.makedirs(r)
                open(os.path.join(r, "tag.txt"), "w").write(name + "\n")
                subprocess.run(["git", "-C", r, "init", "-q", "-b", "main"], check=True)
                open(os.path.join(r, "a.txt"), "w").write("a\n")
                subprocess.run(["git", "-C", r, "add", "."], check=True)
                subprocess.run(["git", "-C", r, "-c", "user.email=e@e", "-c", "user.name=e",
                                "commit", "-q", "-m", "base"], check=True)
                subprocess.run(["git", "-C", r, "checkout", "-q", "-b", "lane/evil-swarm"], check=True)
                open(os.path.join(r, "b.txt"), "w").write("b\n")
                subprocess.run(["git", "-C", r, "add", "."], check=True)
                subprocess.run(["git", "-C", r, "-c", "user.email=e@e", "-c", "user.name=e",
                                "commit", "-q", "-m", "branch work"], check=True)
                return r, subprocess.run(["git", "-C", r, "rev-parse", "HEAD"], capture_output=True,
                                         text=True, check=True).stdout.strip()[:12]
            outside, evil_sha = repo_with_lane("outside")
            own, own_sha = repo_with_lane("own")
            swarm = os.path.join(t, "swarm")
            work = os.path.join(swarm, "work", "job")
            os.makedirs(work)
            subprocess.run(["git", "-C", own, "worktree", "add", "-q", "--detach", work,
                            "lane/evil-swarm"], check=True)
            with open(os.path.join(work, ".git"), encoding="utf-8") as fh:
                gitfile = fh.read().strip()
            target = os.path.join(outside, ".git", "worktrees", "job")
            os.makedirs(target)
            with open(os.path.join(work, ".git"), "w") as fh:
                fh.write("gitdir: %s\n" % target)
            got = delegate_yield.swarm_branch_shas(swarm)
            self.assertNotIn(evil_sha, got)
            with open(os.path.join(work, ".git"), "w") as fh:
                fh.write(gitfile + "\n")
            got = delegate_yield.swarm_branch_shas(swarm)
            self.assertNotIn(evil_sha, got)
            self.assertIn(own_sha, got)

    def test_known_lane_pr_with_head_on_main_skips_commit_fetch(self):
        with tempfile.TemporaryDirectory() as t:
            commits, handoff, home = (os.path.join(t, n) for n in ("commits.csv", "handoff", "home"))
            os.mkdir(handoff); os.makedirs(os.path.join(home, ".cache"))
            short = "abcdef123456"
            write_commits(commits, [commit_row(short, "2026-12-15", on_main=1)])
            with open(os.path.join(handoff, "commits_by_project.csv"), "w", newline="") as fh:
                csv.writer(fh).writerows([["project", "github_repo"], ["p", "octo/repo"]])
            pr = {"number": 1, "mergedAt": "2026-12-16T00:00:00Z", "headRefName": "lane/task-swarm",
                  "headRefOid": short + "0" * 28}
            calls = []
            def fake_run(cmd, *args, **kwargs):
                calls.append(cmd[:3])
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps([pr]), stderr="")
            acc = defaultdict(delegate_yield.blank)
            with mock.patch.object(delegate_yield, "HOME", home), \
                    mock.patch.object(delegate_yield.subprocess, "run", side_effect=fake_run):
                delegate_yield.prs_into(acc, commits, handoff, {"task": "DeepSeek"}, {}, {})
            self.assertEqual(calls, [["gh", "pr", "list"]])
            self.assertEqual(acc[("DeepSeek", "", "2026-12-14")]["prs"], 1)


if __name__ == "__main__":
    unittest.main()
