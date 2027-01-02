"""Edge-case tests for the site scripts. Run: python3 -m unittest tests/test_edge_cases.py"""
import base64
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True)


class EmptyAndMalformedInput(unittest.TestCase):
    def test_check_orphans_reports_missing_home_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "other.html").write_text("<html><body>hi</body></html>")
            p = run("check_orphans.py", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("index.html is missing", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_share_reports_page_without_title_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "index.html").write_text("<html><head></head><body><main>x</main></body></html>")
            p = run("share.py", "check", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("no og:title or <title>", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_mirror_ignores_stylesheet_without_href(self):
        from mirror_eth2_articles import ArticleMirror
        with tempfile.TemporaryDirectory() as d:
            parser = ArticleMirror("https://example.test", "https://example.test", "x", pathlib.Path(d) / "assets")
            parser.feed('<link rel="stylesheet"><p>ok</p>')
            parser.close()
            self.assertEqual("".join(parser.output), "<p>ok</p>")

    def test_project_donut_reports_overflowing_count_without_traceback(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            shutil.copytree(SCRIPTS, root / "scripts")
            (root / "research" / "data").mkdir(parents=True)
            (root / "research" / "building").mkdir(parents=True)
            shutil.copy2(REPO / "research" / "building" / "index.html", root / "research" / "building" / "index.html")
            pj = json.loads((REPO / "research" / "data" / "projects.json").read_text(encoding="utf-8"))
            pj["projects"][0]["commits_all_refs"] = 10 ** 400
            (root / "research" / "data" / "projects.json").write_text(json.dumps(pj), encoding="utf-8")
            p = subprocess.run([sys.executable, "-I", str(root / "scripts" / "token-usage" / "project_donut.py"),
                                str(root / "out.html")], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("project_donut: OverflowError", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_nonadditive_daily_empty_series_keeps_the_old_output(self):
        columns = {
            "grok_requests_daily.csv": "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens",
            "dispatchbench_requests_daily.csv": "date,requests,input,cached_subset,output",
            "delegate_router_daily.csv": "date,invocations,wrapper_input_tokens,wrapper_output_tokens",
            "server_task_runs_daily.csv": "date,agent,runs,input,cached_input,output",
        }
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for name, header in columns.items():
                row = "2026-12-01," + ",".join("1" for _ in header.split(",")[1:]) if name.startswith("grok") else ""
                (root / name).write_text(f"{header}\n{row}\n")
            (root / "out.json").write_text("old")
            p = run("token-usage/nonadditive_daily.py", d, str(root / "out.json"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("no rows for Benchmark, Router, Task runs", p.stderr)
            self.assertEqual((root / "out.json").read_text(), "old")

    def test_nonadditive_daily_refuses_negative_and_oversized_counts(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "grok_requests_daily.csv").write_text(
                "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\n"
                "2026-12-01,-1,10,1,2\n")
            (root / "dispatchbench_requests_daily.csv").write_text(
                "date,requests,input,cached_subset,output\n2026-12-01,1,10,99,2\n")
            (root / "delegate_router_daily.csv").write_text(
                "date,invocations,wrapper_input_tokens,wrapper_output_tokens\n2026-12-01,1,10,2\n")
            (root / "server_task_runs_daily.csv").write_text(
                "date,agent,runs,input,cached_input,output\n2026-12-01,claude,1,10,1,2\n")
            (root / "out.json").write_text("old")
            p = run("token-usage/nonadditive_daily.py", d, str(root / "out.json"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("negative requests", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual((root / "out.json").read_text(), "old")
            (root / "grok_requests_daily.csv").write_text(
                "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\n"
                "2026-12-01,1,10,1,2\n")
            p = run("token-usage/nonadditive_daily.py", d, str(root / "out.json"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("cached_subset exceeds input", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_nonadditive_daily_refuses_row_with_blank_date(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "grok_requests_daily.csv").write_text(
                "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\n"
                "2026-12-01,1,10,1,2\n,50,1000,100,50\n")
            (root / "dispatchbench_requests_daily.csv").write_text(
                "date,requests,input,cached_subset,output\n2026-12-01,1,10,1,2\n")
            (root / "delegate_router_daily.csv").write_text(
                "date,invocations,wrapper_input_tokens,wrapper_output_tokens\n2026-12-01,1,10,2\n")
            (root / "server_task_runs_daily.csv").write_text(
                "date,agent,runs,input,cached_input,output\n2026-12-01,claude,1,10,1,2\n")
            (root / "out.json").write_text("old")
            p = run("token-usage/nonadditive_daily.py", d, str(root / "out.json"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("not a YYYY-MM-DD date", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual((root / "out.json").read_text(), "old")

    def test_nonadditive_daily_accepts_agy_fresh_input_above_cached(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "grok_requests_daily.csv").write_text(
                "date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\n"
                "2026-11-25,1,10,1,2\n")
            (root / "dispatchbench_requests_daily.csv").write_text(
                "date,cli,model,cost_kind,requests,input,cached_subset,output\n"
                "2026-11-25,agy,gemini-4-neon,subscription,96,773792,984301,727796\n")
            (root / "delegate_router_daily.csv").write_text(
                "date,invocations,wrapper_input_tokens,wrapper_output_tokens\n2026-11-25,1,10,2\n")
            (root / "server_task_runs_daily.csv").write_text(
                "date,agent,runs,input,cached_input,output\n2026-11-25,claude,1,10,1,2\n")
            out = root / "out.json"
            p = run("token-usage/nonadditive_daily.py", d, str(out))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("\"Benchmark\"", out.read_text())
            self.assertIn("[\"2026-11-25\",96,773792,0,727796]", out.read_text())
            self.assertIn('"agy_cache_reads_outside_input":{"2026-11-25":984301}', out.read_text())

    def test_sync_handoff_keeps_dim_rows_when_fresh_export_is_header_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            acq, hdir = root / "acq", root / "handoff"
            acq.mkdir(); hdir.mkdir()
            hdr = "date,model,input,output,cache_creation,cache_read\n"
            (acq / "claude_daily_dim.csv").write_text(hdr)
            (hdir / "claude_daily_dim.csv").write_text(hdr + "2026-01-01,m,1,2,3,4\n")
            (acq / "zz_report.txt").write_text("new\n"); (hdir / "zz_report.txt").write_text("old\n")
            p = run("token-usage/sync_handoff.py", str(acq), str(hdir))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual((hdir / "claude_daily_dim.csv").read_text(), hdr + "2026-01-01,m,1,2,3,4\n")
            self.assertEqual((hdir / "zz_report.txt").read_text(), "new\n")

    def test_last7_out_of_range_data_through_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            hand = pathlib.Path(d) / "handoff"
            hand.mkdir()
            (hand / "data_through.txt").write_text("0001-01-01\n")
            (hand / "claude_daily_dim.csv").write_text("date,model,input,output,cache_creation,cache_read\n")
            (hand / "codex_daily_split.csv").write_text("date,fresh_input,cached_input,output\n")
            (hand / "codex_daily_corrected.csv").write_text("date,own_tokens_corrected\n")
            p = run("token-usage/last7.py", str(hand))
            self.assertEqual(p.returncode, 1)
            self.assertIn("last7: data_through.txt is not a usable ISO date", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_last7_oversized_csv_field_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            hand = root / "handoff"
            hand.mkdir()
            (hand / "data_through.txt").write_text("2026-12-28\n")
            (hand / "claude_daily_dim.csv").write_text(
                "date,model,input,output,cache_creation,cache_read\n2026-12-21,claude-sonnet-5-5,1,2,3,"
                + "x" * 200000 + "\n")
            (hand / "codex_daily_split.csv").write_text("date,fresh_input,cached_input,output\n")
            (hand / "codex_daily_corrected.csv").write_text("date,own_tokens_corrected\n")
            p = run("token-usage/last7.py", str(hand))
            self.assertEqual(p.returncode, 1)
            self.assertIn("last7:", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_last7_negative_counts_exit_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            hand = pathlib.Path(d) / "handoff"
            hand.mkdir()
            (hand / "data_through.txt").write_text("2026-12-28\n")
            rows = ["date,model,input,output,cache_creation,cache_read"]
            for day in range(21, 28):
                rows.append(f"2026-12-{day},claude-sonnet-5-5,{'-1' if day == 22 else '10'},2,3,4")
            (hand / "claude_daily_dim.csv").write_text("\n".join(rows) + "\n")
            (hand / "codex_daily_split.csv").write_text(
                "date,fresh_input,cached_input,output\n2026-12-25,5,3,0\n")
            corrected = ["date,own_tokens_corrected"] + [
                f"2026-12-{day},{'20' if day == 25 else '0'}" for day in range(21, 28)]
            (hand / "codex_daily_corrected.csv").write_text("\n".join(corrected) + "\n")
            p = run("token-usage/last7.py", str(hand))
            self.assertEqual(p.returncode, 1)
            self.assertIn("negative input", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_restate_drops_refuses_non_date_daily_max(self):
        # daily.csv is handoff input and its max date becomes the changelog stamp unchecked: a
        # formula-looking date must stop the run before changelog.csv is touched, a real ISO day must not.
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for sub in ("scripts/token-usage", "scripts/data", "research/token-usage", "research/data"):
                (root / sub).mkdir(parents=True)
            shutil.copy2(SCRIPTS / "token-usage/restate_drops.py", root / "scripts/token-usage/restate_drops.py")
            shutil.copy2(SCRIPTS / "safe_write.py", root / "scripts/safe_write.py")
            (root / "scripts/data/check_data.py").write_text(
                "#!/usr/bin/env python3\n"
                "print('FAIL commits_daily.csv: 2026-12-20 fell 100 -> 90 with no \"restated\" changelog entry')\n")
            script = str(root / "scripts/token-usage/restate_drops.py")
            log = root / "research/data/changelog.csv"
            before = "date,section,text\n2026-12-30,gaps,prior note\n"
            log.write_text(before)
            daily = root / "research/token-usage/daily.csv"
            daily.write_text("date,commits_landed\n2026-12-30,5\n=SUM(A1:A2),5\n")
            p = subprocess.run([sys.executable, script], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("restate_drops:", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(log.read_text(), before)
            daily.write_text("date,commits_landed\n2026-12-30,5\n2026-12-31,5\n")
            p = subprocess.run([sys.executable, script], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("2026-12-31,gaps,", log.read_text())

    def test_explainer_copy_without_argument_prints_usage(self):
        p = run("build_explainer_copy.py")
        self.assertEqual(p.returncode, 1)
        self.assertIn("OUT_DIR", p.stderr)
        self.assertNotIn("Traceback", p.stderr)


class MoreEdgeCases(unittest.TestCase):
    def test_check_orphans_ignores_malformed_href_url(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "index.html").write_text('<html><body><a href="http://[::1">x</a></body></html>')
            p = run("check_orphans.py", d)
            self.assertEqual(p.returncode, 0)
            self.assertNotIn("Traceback", p.stderr)

    def test_share_check_reports_unreadable_card(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "assets" / "cards").mkdir(parents=True)
            (root / "assets" / "cards" / "home.jpg").write_bytes(b"not an image")
            (root / "index.html").write_text(
                "<html><head><title>Home</title></head><body><main><p>hi</p></main></body></html>")
            applied = run("share.py", "apply", d)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            p = run("share.py", "check", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("not a readable image", p.stdout)
            self.assertNotIn("Traceback", p.stderr)

    def test_share_apply_page_without_head_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "assets" / "cards").mkdir(parents=True)
            (root / "assets" / "cards" / "home.jpg").write_bytes(
                base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="))
            page = root / "index.html"
            page.write_text("<html><title>Home</title><body><main><p>hi</p></main></body></html>")
            before = page.read_text()
            p = run("share.py", "apply", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("no </head>", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(page.read_text(), before)

    def test_share_apply_video_page_without_head_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "index.html").write_text(
                "<html><title>Home</title><body><main><video poster='p.jpg' aria-label='Film'>"
                "<source src='f.mp4' type='video/mp4'></video></main></body></html>".replace("'", '"'))
            p = run("share.py", "apply", d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("no <head>", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_commits_by_project_accepts_header_only_previous_csv(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            cols = ["project", "github_repo", "visibility", "commits_since_2025-10_claude",
                    "commits_since_2025-10_codex", "commits_since_2025-10_other",
                    "commits_since_2025-10_human", "commits_since_2025-10_total",
                    "first_commit_all_history", "last_commit", "commits_all_history_total"]
            (root / "prev.csv").write_text(",".join(cols) + "\n")
            (root / "scoped.csv").write_text(
                "project,scope,date_utc,tools_scoped\nproj,mine,2026-01-02,claude\n")
            p = run("commits_by_project.py", str(root / "scoped.csv"), str(root / "prev.csv"), str(root / "out.csv"))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("\nproj,", (root / "out.csv").read_text())

    def test_commits_by_project_keeps_previous_project_absent_from_sweep(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            cols = ["project", "github_repo", "visibility", "commits_since_2025-10_claude",
                    "commits_since_2025-10_codex", "commits_since_2025-10_other",
                    "commits_since_2025-10_human", "commits_since_2025-10_total",
                    "first_commit_all_history", "last_commit", "commits_all_history_total"]
            (root / "prev.csv").write_text(
                ",".join(cols) + "\npublicrepo,org/pub,public,0,0,0,0,0,,,0\n")
            (root / "scoped.csv").write_text(
                "project,scope,date_utc,tools_scoped\nother,mine,2026-01-02,claude\n")
            p = run("commits_by_project.py", str(root / "scoped.csv"), str(root / "prev.csv"), str(root / "out.csv"))
            self.assertEqual(p.returncode, 0, p.stderr)
            out = (root / "out.csv").read_text()
            self.assertIn("publicrepo,org/pub,public,0,0,0,0,0,,,0", out)

    def test_commits_by_project_empty_previous_csv_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "prev.csv").write_text("")
            (root / "scoped.csv").write_text("project,scope,date_utc,tools_scoped\n")
            p = run("commits_by_project.py", str(root / "scoped.csv"), str(root / "prev.csv"), str(root / "out.csv"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("missing header row", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_commits_by_project_refuses_date_utc_that_is_not_ymd(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "prev.csv").write_text(
                "project,github_repo,visibility,commits_since_2025-10_total,first_commit_all_history,"
                "last_commit,commits_all_history_total\n")
            (root / "scoped.csv").write_text(
                "project,scope,date_utc,tools_scoped\nproj,mine,2026-13-45,claude\n")
            p = run("commits_by_project.py", str(root / "scoped.csv"), str(root / "prev.csv"), str(root / "out.csv"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("not YYYY-MM-DD", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertFalse((root / "out.csv").exists())

    def test_check_wren_jobs_missing_page_exits_cleanly(self):
        import check_wren_jobs
        from unittest import mock
        with mock.patch.object(check_wren_jobs, "PAGE", "/nonexistent/page.html"), \
                mock.patch.object(check_wren_jobs, "host_jobs", lambda: set()):
            with self.assertRaises(SystemExit) as cm:
                check_wren_jobs.main()
            self.assertIn("check_wren_jobs", str(cm.exception))

    def test_portfolio_inventory_malformed_and_missing_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "portfolio.html").write_text("<html></html>")
            (root / "index.html").write_text("<html></html>")
            p = subprocess.run([sys.executable, str(SCRIPTS / "portfolio_inventory.py"), "--check"],
                               cwd=d, capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("repo-snapshot", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            p = subprocess.run([sys.executable, str(SCRIPTS / "portfolio_inventory.py"), "--bogus"],
                               cwd=d, capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("usage:", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_seo_reports_malformed_page_without_traceback(self):
        import seo
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "research" / "x").mkdir(parents=True)
            (root / "research" / "wren" / "jobs").mkdir(parents=True)
            head = '<html><head><title>t</title><meta name="description" content="d">%s</head></html>'
            (root / "index.html").write_text(head % "")
            (root / "research.html").write_text(head % "")
            (root / "portfolio.html").write_text(head % "")
            (root / "research" / "x" / "index.html").write_text(head % '<meta property="og:image" content="i">')
            (root / "research" / "wren" / "jobs" / "index.html").write_text(head % '<meta property="og:image" content="i">')
            (root / "llms.txt").write_text("")
            (root / "robots.txt").write_text("")
            (root / "sitemap.xml").write_text("<urlset></urlset>")
            with mock.patch.object(seo, "ROOT", root):
                self.assertEqual(seo.run(False), 1)
                (root / "research" / "x" / "index.html").write_text('<html><body>no head</body></html>')
                self.assertEqual(seo.run(False), 1)


class BuildAndParseEdgeCases(unittest.TestCase):
    def test_check_orphans_site_host_is_case_insensitive(self):
        import check_orphans as co
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "page.html").write_text("<html>page</html>")
            self.assertEqual(co.resolve(d, "index.html", "https://CHIMERICLABS.XYZ/page.html"), "page.html")
            self.assertEqual(
                co.resolve(d, "index.html", "https://CHIMERA-DEFI.GITHUB.IO/chimericlabs-llc/page.html"), "page.html")

    def test_explainer_copy_malformed_source_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "scripts").mkdir()
            (root / "scripts" / "build_explainer_copy.py").write_text(
                (SCRIPTS / "build_explainer_copy.py").read_text())
            (root / "research" / "sha256").mkdir(parents=True)
            (root / "research" / "sha256" / "index.html").write_text("<html><body>no main</body></html>")
            p = subprocess.run([sys.executable, str(root / "scripts" / "build_explainer_copy.py"),
                                str(root / "out")], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("no <main>", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_explainer_copy_missing_breadcrumb_exits_cleanly(self):
        import build_explainer_copy as be
        with self.assertRaises(ValueError) as cm:
            be.build("<html><main><p>no crumb</p></main></html>", None)
        self.assertIn("breadcrumb", str(cm.exception))

    def test_filmkit_malformed_films_json_exits_cleanly(self):
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "films.json").write_text('{"description": "d", "films": [{"id": "x"}]}')
            (root / "index.html").write_text("<html></html>")
            with mock.patch.object(bf, "DIR", root), mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                with self.assertRaises(SystemExit) as cm:
                    bf.main()
                self.assertIn("missing", str(cm.exception))
                self.assertIn("title", str(cm.exception))

    def test_filmkit_invalid_media_path_exits_cleanly(self):
        import json
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            film = {"id": "x", "title": "X", "seconds": 1, "aspect": "1:1", "w": 1, "h": 1,
                    "poster": "p.jpg", "mp4": "bad\x00.mp4", "line": "L", "credits": "C"}
            (root / "films.json").write_text(json.dumps({"description": "d", "films": [film]}))
            (root / "index.html").write_text("<html></html>")
            with mock.patch.object(bf, "ROOT", root), mock.patch.object(bf, "DIR", root), \
                    mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                with self.assertRaises(SystemExit) as cm:
                    bf.main()
                self.assertIn("not a valid path", str(cm.exception))

    def test_filmkit_huge_integer_exits_cleanly(self):
        import json
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            film = {"id": "x", "title": "X", "seconds": 1, "aspect": "1:1", "w": 10 ** 400, "h": 1,
                    "poster": "p.jpg", "mp4": "m.mp4", "line": "L", "credits": "C"}
            (root / "films.json").write_text(json.dumps({"description": "d", "films": [film]}))
            (root / "index.html").write_text("<html></html>")
            with mock.patch.object(bf, "ROOT", root), mock.patch.object(bf, "DIR", root), \
                    mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                with self.assertRaises(SystemExit) as cm:
                    bf.main()
                self.assertIn("field w must be a positive number", str(cm.exception))

    def test_filmkit_falsy_wrong_type_groups_and_labels_exit_cleanly(self):
        import json
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            film = {"id": "x", "title": "X", "seconds": 1, "aspect": "1:1", "w": 1, "h": 1,
                    "poster": "p.jpg", "mp4": "m.mp4", "line": "L", "credits": "C"}
            (root / "p.jpg").write_text("x")
            (root / "m.mp4").write_text("x")
            page = ('<head><meta name="description" content="old"></head><body>'
                    '<!-- gen:toc -->x<!-- /gen:toc --><!-- gen:count -->x<!-- /gen:count -->'
                    '<!-- gen:films -->x<!-- /gen:films --></body>')
            (root / "index.html").write_text(page)
            cases = [
                ({"groups": {}}, "groups must be a list"),
                ({"groups": None}, "groups must be a list"),
                ({"groups": ""}, "groups must be a list"),
                ({"groups": 0}, "groups must be a list"),
                ({"groups": False}, "groups must be a list"),
                ({"groups": [{"id": "g", "title": "G", "films": ["x"], "labels": []}]},
                 "labels must map film ids to strings"),
            ]
            for extra, message in cases:
                (root / "films.json").write_text(json.dumps({"description": "d", "films": [film], **extra}))
                with mock.patch.object(bf, "ROOT", root), mock.patch.object(bf, "DIR", root), \
                        mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                    with self.assertRaises(SystemExit) as cm:
                        bf.main()
                    self.assertIn(message, str(cm.exception))

    def test_filmkit_empty_groups_builds_the_default_page(self):
        import json
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            film = {"id": "x", "title": "X", "seconds": 1, "aspect": "1:1", "w": 1, "h": 1,
                    "poster": "p.jpg", "mp4": "m.mp4", "line": "L", "credits": "C"}
            (root / "p.jpg").write_text("x")
            (root / "m.mp4").write_text("x")
            page = ('<head><meta name="description" content="old"></head><body>'
                    '<!-- gen:toc -->x<!-- /gen:toc --><!-- gen:count -->x<!-- /gen:count -->'
                    '<!-- gen:films -->x<!-- /gen:films --></body>')
            (root / "index.html").write_text(page)
            (root / "films.json").write_text(json.dumps({"description": "d", "films": [film], "groups": []}))
            with mock.patch.object(bf, "ROOT", root), mock.patch.object(bf, "DIR", root), \
                    mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                bf.main()
            out = (root / "index.html").read_text()
            self.assertIn('href="#x"', out)
            self.assertIn('id="x"', out)
            self.assertIn("One", out)

    def test_filmkit_falsy_wrong_type_credits_exit_cleanly(self):
        import json
        import build_filmkit_page as bf
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            film = {"id": "x", "title": "X", "seconds": 1, "aspect": "1:1", "w": 1, "h": 1,
                    "poster": "p.jpg", "mp4": "m.mp4", "line": "L", "credits": "C"}
            (root / "p.jpg").write_text("x")
            (root / "m.mp4").write_text("x")
            page = ('<head><meta name="description" content="old"></head><body>'
                    '<!-- gen:toc -->x<!-- /gen:toc --><!-- gen:count -->x<!-- /gen:count -->'
                    '<!-- gen:films -->x<!-- /gen:films --></body>')
            (root / "index.html").write_text(page)
            for creds in ({}, 0, False, "", None):
                (root / "films.json").write_text(json.dumps({"description": "d", "films": [film], "credits": creds}))
                with mock.patch.object(bf, "ROOT", root), mock.patch.object(bf, "DIR", root), \
                        mock.patch.object(sys, "argv", ["build_filmkit_page.py"]):
                    with self.assertRaises(SystemExit) as cm:
                        bf.main()
                    self.assertIn("credits must be a list", str(cm.exception))


class RetryEdgeCases(unittest.TestCase):
    def test_mirror_refreshes_articles_between_runs(self):
        import io
        import mirror_eth2_articles as m
        from unittest import mock

        source = "https://example.test"
        self.addCleanup(m.fetch.cache_clear)
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(m, "ARTICLES", {"a": ("Title",)}), \
                mock.patch.object(m, "urlopen") as request:
            for version in ("first", "second"):
                page = f"<title>Title</title><main>{version}</main>"
                request.return_value = io.BytesIO(page.encode())
                m.mirror(source, source, d)
                self.assertEqual((pathlib.Path(d) / "a/index.html").read_text(), page)

    def test_mirror_retries_after_truncated_response(self):
        import http.client
        import mirror_eth2_articles as m
        from unittest import mock

        class Response:
            def __init__(self, body):
                self.body = body
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return self.body

        calls = []

        def fake_urlopen(url, timeout=0):
            calls.append(url)
            if len(calls) < 3:
                raise http.client.IncompleteRead(b"partial")
            return Response(b"ok")

        m.fetch.cache_clear()
        try:
            with mock.patch.object(m, "urlopen", fake_urlopen), mock.patch.object(m.time, "sleep", lambda _: None):
                self.assertEqual(m.fetch("https://example.test/truncated"), b"ok")
            self.assertEqual(len(calls), 3)
        finally:
            m.fetch.cache_clear()

    def test_mirror_failed_fetch_exits_cleanly(self):
        import mirror_eth2_articles as m
        from unittest import mock
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(m, "mirror", side_effect=ValueError("Could not fetch x")):
            with self.assertRaises(SystemExit) as cm, \
                    mock.patch.object(sys, "argv", ["mirror_eth2_articles.py", "--out", d]):
                m.main()
            self.assertEqual(cm.exception.code, 1)

    def test_mirror_failure_leaves_no_partial_pages(self):
        import mirror_eth2_articles as m
        from unittest import mock

        page = b"<html><head><title>Title</title></head><body><main><p>hi</p></main></body></html>"

        def fake_fetch(url, *args, **kwargs):
            if "second" in url:
                raise ValueError("Could not fetch second")
            return page

        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "out"
            with mock.patch.object(m, "ARTICLES", {"first": ("Title",), "second": ("Title",)}), \
                    mock.patch.object(m, "fetch", fake_fetch):
                with self.assertRaises(ValueError):
                    m.mirror("https://example.test", "https://example.test", out)
            self.assertFalse((out / "first" / "index.html").exists())

    def test_fetch_refuses_an_oversized_response(self):
        import mirror_eth2_articles as m
        from unittest import mock

        class Response:
            def __init__(self):
                self.calls = 0
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return "https://example.test/big"
            def read(self, amt=None):
                self.calls += 1
                return b"x" * (amt if amt is not None else 32 * 1024 * 1024)

        response = Response()
        m.fetch.cache_clear()
        try:
            with mock.patch.object(m, "urlopen", lambda url, timeout=0: response):
                with self.assertRaises(ValueError):
                    m.fetch("https://example.test/big")
            self.assertEqual(response.calls, 1)
        finally:
            m.fetch.cache_clear()

    def test_fetch_bounds_the_read_even_when_content_length_is_small(self):
        import mirror_eth2_articles as m
        from unittest import mock

        class Response:
            headers = {"Content-Length": "10"}
            def __init__(self):
                self.read_args = []
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return "https://example.test/big"
            def read(self, amt=None):
                self.read_args.append(amt)
                return b"x" * (amt if amt is not None else 32 * 1024 * 1024)

        response = Response()
        m.fetch.cache_clear()
        try:
            with mock.patch.object(m, "urlopen", lambda url, timeout=0: response):
                with self.assertRaises(ValueError):
                    m.fetch("https://example.test/big")
            self.assertTrue(response.read_args)
            self.assertTrue(all(
                amt is not None and amt <= m.MAX_FETCH_BYTES + 1 for amt in response.read_args))
        finally:
            m.fetch.cache_clear()

    def test_fetch_retries_a_truncated_declared_response(self):
        import mirror_eth2_articles as m
        from unittest import mock

        class Response:
            headers = {"Content-Length": "10"}
            def __init__(self, body):
                self.body = body
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def geturl(self):
                return "https://example.test/page"
            def read(self, amt=None):
                return self.body if amt is None else self.body[:amt]

        calls = []

        def fake_urlopen(url, timeout=0):
            calls.append(url)
            return Response(b"short")

        m.fetch.cache_clear()
        try:
            with mock.patch.object(m, "urlopen", fake_urlopen), \
                    mock.patch.object(m.time, "sleep", lambda _: None):
                with self.assertRaises(ValueError):
                    m.fetch("https://example.test/page")
            self.assertEqual(len(calls), 3)
        finally:
            m.fetch.cache_clear()


class ConcurrentEdgeCases(unittest.TestCase):
    def test_concurrent_share_apply_never_reads_partial_pages(self):
        import concurrent.futures
        gif = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==")
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "assets" / "cards").mkdir(parents=True)
            for i in range(30):
                rel = "index.html" if i == 0 else f"p{i}/index.html"
                page = root / rel
                page.parent.mkdir(parents=True, exist_ok=True)
                page.write_text(f"<html><head><title>Page {i}</title></head>"
                                f"<body><main><p>hello {i}</p></main></body></html>")
                card = "home.jpg" if i == 0 else f"p{i}.jpg"
                (root / "assets" / "cards" / card).write_bytes(gif)
            first = run("share.py", "apply", d)
            self.assertEqual(first.returncode, 0, first.stderr)
            expected = {str(p.relative_to(root)): p.read_text() for p in root.rglob("*.html")}

            def apply(_):
                return subprocess.run([sys.executable, str(SCRIPTS / "share.py"), "apply", d],
                                      capture_output=True, text=True)

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(apply, range(8)))
            for result in results:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
            after = {str(p.relative_to(root)): p.read_text() for p in root.rglob("*.html")}
            self.assertEqual(after, expected)
            self.assertEqual(list(root.rglob(".*.tmp")), [])


class MalformedEncodingAndHugeInput(unittest.TestCase):
    def test_share_reports_non_utf8_page_without_writing_it(self):
        with tempfile.TemporaryDirectory() as d:
            page = pathlib.Path(d) / "index.html"
            page.write_bytes(b"<html><head><title>Bad \xff</title></head><body><main><p>hi</p></main></body></html>")
            before = page.read_bytes()
            for command in ("check", "apply", "cards"):
                p = run("share.py", command, d)
                self.assertEqual(p.returncode, 1, command)
                self.assertIn("not valid UTF-8", p.stderr)
                self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(page.read_bytes(), before)

    def test_portfolio_inventory_reports_non_utf8_page(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "portfolio.html").write_bytes(
                b'<script type="application/json" id="repo-snapshot">{"repos":[]}</script>'
                b"<!--inventory-list--><!--/inventory-list-->\xff")
            (root / "index.html").write_text(
                '<div class="band-ro">0</div><div class="fl-label band-cap">Original public repos on GitHub</div>')
            p = subprocess.run([sys.executable, str(SCRIPTS / "portfolio_inventory.py"), "--check"],
                               cwd=d, capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("utf-8", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_check_wren_jobs_reports_non_utf8_page(self):
        import check_wren_jobs
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            page = pathlib.Path(d) / "page.html"
            page.write_bytes(b"<h2>Jobs (1)</h2>\xff")
            with mock.patch.object(check_wren_jobs, "PAGE", str(page)), \
                    mock.patch.object(check_wren_jobs, "host_jobs", lambda: set()):
                with self.assertRaises(SystemExit) as cm:
                    check_wren_jobs.main()
                self.assertIn("check_wren_jobs", str(cm.exception))

    def test_commits_by_project_refuses_symlinked_output_parent(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            outside = root / "outside"
            (outside / "sub").mkdir(parents=True)
            (root / "site").mkdir()
            (root / "site" / "link").symlink_to(outside, target_is_directory=True)
            (root / "prev.csv").write_text(
                "project,github_repo,visibility,commits_since_2025-10_total,first_commit_all_history,"
                "last_commit,commits_all_history_total\n")
            (root / "scoped.csv").write_text(
                "project,scope,date_utc,tools_scoped\nproj,mine,2026-01-02,claude\n")
            p = run("commits_by_project.py", str(root / "scoped.csv"), str(root / "prev.csv"),
                    str(root / "site" / "link" / "sub" / "out.csv"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("symlinked directory", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(list((outside / "sub").iterdir()), [])

    def test_commits_by_project_reports_oversized_csv_field(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "scoped.csv").write_text(
                "project,scope,date_utc,tools_scoped\nproj,mine,2026-01-02," + "x" * 200_000 + "\n")
            (root / "prev.csv").write_text(
                "project,github_repo,visibility,commits_since_2025-10_total,first_commit_all_history,"
                "last_commit,commits_all_history_total\n")
            p = run("commits_by_project.py", str(root / "scoped.csv"), str(root / "prev.csv"), str(root / "out.csv"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("field larger than field limit", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_building_page_reports_oversized_csv_field(self):
        import os
        import build_building_page as bp
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "research" / "token-usage").mkdir(parents=True)
            (root / "projects.json").write_text('{"data_through":"2026-12-01","projects":[],"carried":[]}')
            (root / "before_ai.json").write_text("{}")
            (root / "research" / "token-usage" / "data.json").write_text('{"range_summaries":{}}')
            (root / "commits_daily.csv").write_text("date,commits_all_refs\n2026-01-01," + "9" * 200_000 + "\n")
            old = os.getcwd()
            os.chdir(root)
            try:
                with mock.patch.object(bp, "TOKENS", str(root / "research" / "token-usage" / "data.json")), \
                        mock.patch.object(sys, "argv", ["build_building_page.py", "--data", ".", "--page", "page.html"]):
                    with self.assertRaises(SystemExit) as cm:
                        bp.main()
            finally:
                os.chdir(old)
            self.assertIn("field larger than field limit", str(cm.exception))

    def test_other_csv_scripts_report_oversized_fields_cleanly(self):
        big = "x" * 200_000
        cases = {}
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            log = root / "log.jsonl"
            log.write_text("")
            ledger = root / "ledger.csv"
            ledger.write_text("date,requests,prompt_tokens,cached_prompt_subset,completion_tokens\n"
                              f"2026-01-01,{big},1,1,1\n")
            cases["grok_daily"] = ("token-usage/grok_daily.py", log, ledger)
            hand = root / "hand"
            hand.mkdir()
            (hand / "claude_daily_dim.csv").write_text(
                "date,model,input,output,cache_creation,cache_read\n"
                f"2026-01-01,m,{big},1,1,1\n")
            cases["events"] = ("data/events.py", hand)
            acq, hdir = root / "acq", root / "hdir"
            acq.mkdir()
            hdir.mkdir()
            (acq / "claude_daily_dim.csv").write_text(
                "date,model,input,output,cache_creation,cache_read\n2026-01-01,m,1,2,3,4\n")
            (hdir / "claude_daily_dim.csv").write_text(
                "date,model,input,output,cache_creation,cache_read\n"
                f"2026-01-01,m,{big},2,3,4\n")
            cases["sync_handoff"] = ("token-usage/sync_handoff.py", acq, hdir)
            data = root / "data.json"
            data.write_text('{"partial_today":"2026-12-01"}')
            commits = root / "commits.csv"
            commits.write_text(
                "date_utc,scope,license,copied_from,is_merge,on_main,files,project,author,subject,"
                "tools_scoped,coauthors,removed_src,removed_test,removed_doc,removed_cfg,removed_other,"
                "removed_noise,added_src,added_test,added_doc,added_cfg,added_other,added_noise\n"
                f"2026-01-01,mine,,,,False,1,{big},a,s,c,,0,0,0,0,0,0,0,0,0,0,0,0\n")
            cases["build_daily"] = ("token-usage/build_daily.py", commits, data, root / "daily.csv")
            for name, (script, *args) in cases.items():
                with self.subTest(script=name):
                    p = run(script, *args)
                    self.assertEqual(p.returncode, 1)
                    self.assertIn("field larger than field limit", p.stderr)
                    self.assertNotIn("Traceback", p.stderr)


class CodexDays(unittest.TestCase):
    def test_a_session_that_runs_for_days_counts_on_the_days_it_ran(self):
        sys.path.insert(0, str(SCRIPTS / "token-usage"))
        import codex_daily_split
        event = lambda day, total: (day, "m", 0, 0, 0, 0, total)
        files = [{"file": "old.jsonl.zst", "sid": "s", "last_ts": "2026-10-01T00:00Z", "first_total": "10", "last_total": "110"},
                 {"file": "old-child.jsonl.zst", "sid": "s", "last_ts": "2026-10-01T00:00Z", "first_total": "0", "last_total": "50"},
                 {"file": "long.jsonl", "sid": "s", "last_ts": "2026-12-31T04:00Z", "first_total": "5", "last_total": "905"}]
        sess = {"long": ("", [event("2026-12-29", 5), event("2026-12-29", 305), event("2026-12-30", 805), event("2026-12-31", 905)])}
        self.assertEqual(codex_daily_split.by_day(files, sess, ["2026-12-28"]),
                         [["2026-10-01", 150, 160], ["2026-12-28", 0, 0], ["2026-12-29", 300, 305], ["2026-12-30", 500, 500], ["2026-12-31", 100, 100]])


class DecompressionFailure(unittest.TestCase):
    def test_codex_split_raises_when_zstd_fails_instead_of_returning_empty(self):
        sys.path.insert(0, str(SCRIPTS / "token-usage"))
        import codex_daily_split
        with tempfile.TemporaryDirectory() as tmp:
            broken = pathlib.Path(tmp) / "session.jsonl.zst"
            broken.write_bytes(b"corrupt archive")
            with self.assertRaises(RuntimeError) as cm:
                codex_daily_split.parse(str(broken))
            self.assertIn("zstd failed", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
