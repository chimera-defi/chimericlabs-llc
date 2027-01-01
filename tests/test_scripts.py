#!/usr/bin/env python3
"""Regression tests for uncovered site-check and data helpers. Run: python3 -m unittest tests/test_scripts.py"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "data"))

import build_building_page as bp  # noqa: E402
import check_orphans as co  # noqa: E402
import film_tokens as ft  # noqa: E402
import share  # noqa: E402


class LaneBenchLabDate(unittest.TestCase):
    def test_lab_date_comes_from_the_published_window(self):
        html = (ROOT / "research/lane-bench/index.html").read_text(encoding="utf-8")
        self.assertIn("<time data-date></time>", html)
        self.assertNotIn('datetime="2026-12-22"', html)
        js = (ROOT / "research/lane-bench/chart.js").read_text(encoding="utf-8")
        self.assertIn('querySelectorAll("[data-date]")', js)
        data = json.loads((ROOT / "research/lane-bench/data.json").read_text(encoding="utf-8"))
        self.assertTrue(data.get("end"))


class FilmTokenWeight(unittest.TestCase):
    def test_only_opus_and_sonnet_5_5_get_half_weight(self):
        self.assertEqual(ft.weight("claude-opus-5-5"), 0.05)
        self.assertEqual(ft.weight("claude-sonnet-5-5"), 0.05)
        self.assertEqual(ft.weight("sonnet-5-5"), 0.05)
        self.assertEqual(ft.weight("claude-sonnet-5"), 0.1)
        self.assertEqual(ft.weight("sonnet-5"), 0.1)
        self.assertEqual(ft.weight("claude-sonnet-5-2025"), 0.1)
        self.assertEqual(ft.weight("claude-fable-5-1"), 0.025)
        self.assertEqual(ft.weight("claude-haiku-4-5"), 0.1)
        self.assertEqual(ft.weight(None), 0.1)


class OrphanResolve(unittest.TestCase):
    def test_directory_link_without_trailing_slash_resolves_to_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<html><a href='foo'>foo</a></html>")
            (root / "foo").mkdir()
            (root / "foo" / "index.html").write_text("<html>foo</html>")
            self.assertEqual(co.resolve(str(root), "index.html", "foo"), "foo/index.html")
            self.assertEqual(co.resolve(str(root), "index.html", "foo?x=1#top"), "foo/index.html")
            self.assertEqual(co.resolve(str(root), "index.html", "foo/"), "foo/index.html")
            self.assertIsNone(co.resolve(str(root), "index.html", "https://example.com/foo"))
            self.assertEqual(co.resolve(str(root), "index.html", "https://chimericlabs.xyz/foo"), "foo/index.html")
            self.assertEqual(co.resolve(str(root), "index.html", "https://chimera-defi.github.io/chimericlabs-llc/foo"), "foo/index.html")
            self.assertIsNone(co.resolve(str(root), "index.html", "https://chimera-defi.github.io/chimericlabs-llcfoo"))
            self.assertIsNone(co.resolve(str(root), "index.html", "https://chimera-defi.github.io/chimericlabs-llc-evil/x.html"))


class BrokenLinkCheck(unittest.TestCase):
    def test_missing_same_site_target_fails_and_is_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text(
                "<html><head><title>Home</title></head><body><a href='missing.html'>x</a></body></html>")
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_orphans.py"), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("index.html -> missing.html", p.stdout)

    def test_directory_link_without_index_fails_as_broken(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text(
                "<html><head><title>Home</title></head><body><a href='sub'>x</a></body></html>")
            (root / "sub").mkdir()
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_orphans.py"), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("index.html -> sub", p.stdout)


class OrphanLinkRel(unittest.TestCase):
    def test_link_rel_values_match_case_insensitively_and_by_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<html><link rel='AlTeRnAtE' href='f.html'></html>")
            (root / "f.html").write_text("<html><head><title>F</title></head></html>")
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_orphans.py"), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertIn("2 of 2 pages reachable", p.stdout)


class DonutHtml(unittest.TestCase):
    def test_fewer_than_three_slices_do_not_crash(self):
        for n in (1, 2):
            slices = [{"key": f"k{i}", "label": f"L{i}", "n": 10 * (i + 1), "colour": "c"} for i in range(n)]
            total = sum(s["n"] for s in slices)
            figure, _ = bp.donut_html(slices, total, "2026-12-14")
            self.assertIn("Largest: ", figure)
            self.assertIn(f"{slices[-1]['label']} ", figure)

    def test_three_slices_keep_all_labeled_largest(self):
        slices = [{"key": "a", "label": "A", "n": 50, "colour": "c"},
                  {"key": "b", "label": "B", "n": 30, "colour": "c"},
                  {"key": "c", "label": "C", "n": 20, "colour": "c"}]
        figure, _ = bp.donut_html(slices, 100, "2026-12-14")
        self.assertIn("Largest: A 50.0%, B 30.0%, C 20.0%.", figure)


class BuildGroupsCarried(unittest.TestCase):
    def test_carried_list_of_dicts_suppresses_missing_group_error(self):
        carried = [{"label": label} for _, label, _ in bp.GROUPS]
        project = {"label": "Experiments monorepo", "commits_all_refs": 3,
                   "first": "2026-01-01", "last": "2026-01-02", "repos": {}}
        groups = bp.build_groups([project], carried)
        self.assertEqual(groups["experiments"]["n"], 3)
        self.assertEqual(groups["eth2"]["n"], 0)

    def test_carried_mapping_and_plain_labels_are_accepted(self):
        labels = [label for _, label, _ in bp.GROUPS[1:]]
        project = {"label": "Experiments monorepo", "commits_all_refs": 1,
                   "first": "2026-01-01", "last": "2026-01-02", "repos": {}}
        self.assertEqual(bp.build_groups([project], {label: {} for label in labels})["experiments"]["n"], 1)
        self.assertEqual(bp.build_groups([project], labels)["experiments"]["n"], 1)

    def test_alias_label_slugifying_to_a_named_key_gets_its_own_group(self):
        carried = [label for _, label, _ in bp.GROUPS]
        project = {"label": "skills", "commits_all_refs": 5,
                   "first": "2026-01-01", "last": "2026-01-02", "repos": {}}
        groups = bp.build_groups([project], carried)
        alias = [g for g in groups.values() if g["label"] == "skills"]
        self.assertEqual(len(alias), 1)
        self.assertEqual((alias[0]["n"], alias[0]["aliased"]), (5, True))
        self.assertEqual(groups["skills"]["n"], 0)


class ShareAttributes(unittest.TestCase):
    def test_meta_and_attr_accept_attribute_order_quotes_and_entities(self):
        src = ('<meta content="A &amp; B" property="og:title">'
               "<meta name='description' content='desc'>")
        self.assertEqual(share.meta(src, "og:title"), "A & B")
        self.assertEqual(share.meta(src, "description"), "desc")
        self.assertEqual(share.meta(src, "missing"), None)
        tag = "<video poster='p.jpg' aria-label=\"Film\" data-id='x' id='v1'>"
        self.assertEqual(share.attr(tag, "poster"), "p.jpg")
        self.assertEqual(share.attr(tag, "aria-label"), "Film")
        self.assertEqual(share.attr(tag, "id"), "v1")


class ShareWatchPaths(unittest.TestCase):
    def test_root_index_video_page_links_two_levels_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets" / "cards").mkdir(parents=True)
            (root / "assets" / "cards" / "home.jpg").write_bytes(b"card")
            (root / "watch" / "film").mkdir(parents=True)
            (root / "watch" / "film" / "card.jpg").write_bytes(b"card")
            (root / "index.html").write_text(
                '<html><head><title>Home</title></head><body><main><h2 id="film">Film</h2>'
                '<video poster="poster.png" aria-label="Film" width="1280" height="720">'
                '<source src="film.mp4" type="video/mp4"></video></main></body></html>')
            share.apply(root)
            doc = (root / "watch" / "film" / "index.html").read_text()
            self.assertIn('href="../../assets/', doc)
            self.assertIn('poster="../../poster.png"', doc)
            self.assertIn('src="../../film.mp4"', doc)
            self.assertIn('href="../../#film"', doc)
            self.assertNotIn('../../../', doc)

    def test_nested_page_root_relative_video_paths_resolve_from_site_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets" / "cards").mkdir(parents=True)
            (root / "assets" / "cards" / "research-foo.jpg").write_bytes(b"card")
            (root / "watch" / "research-foo" / "film").mkdir(parents=True)
            (root / "watch" / "research-foo" / "film" / "card.jpg").write_bytes(b"card")
            (root / "research" / "foo").mkdir(parents=True)
            (root / "research" / "foo" / "index.html").write_text(
                '<html><head><title>Foo</title></head><body><main><h2 id="film">Film</h2>'
                '<video poster="/poster.png" aria-label="Film" width="720" height="1280">'
                '<source src="/films/film.mp4" type="video/mp4">'
                '<track kind="captions" src="/captions/en.vtt"></video></main></body></html>')
            share.apply(root)
            doc = (root / "watch" / "research-foo" / "film" / "index.html").read_text()
            self.assertIn('poster="../../../poster.png"', doc)
            self.assertIn('src="../../../films/film.mp4"', doc)
            self.assertIn('src="../../../captions/en.vtt"', doc)

    def test_cards_resolve_root_relative_poster_for_video_and_page(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets" / "cards").mkdir(parents=True)
            Image.new("RGB", (400, 200), "#123456").save(root / "poster.png")
            page = root / "research" / "foo" / "index.html"
            page.parent.mkdir(parents=True)
            page.write_text(
                '<html><head><title>Foo</title><meta property="og:image" content="/poster.png"></head>'
                '<body><main><h2>Clip</h2><video poster="/poster.png" aria-label="Clip">'
                '<source src="/films/film.mp4" type="video/mp4"></video></main></body></html>')
            share.cards(root)
            self.assertTrue((root / "watch" / "research-foo" / "film" / "card.jpg").is_file())
            with Image.open(root / "assets" / "cards" / "research-foo.jpg") as im:
                self.assertEqual(im.width, im.height * 2)


class RefreshLaneBench(unittest.TestCase):
    def test_lane_bench_runs_after_the_last_daily_rebuild_on_the_fresh_table(self):
        lines = (ROOT / "scripts" / "token-usage" / "refresh.sh").read_text(encoding="utf-8").splitlines()
        code = [(i, line) for i, line in enumerate(lines) if not line.lstrip().startswith("#")]
        bench = [i for i, line in code if "lane_bench.py" in line]
        daily = [i for i, line in code if "build_daily.py" in line]
        self.assertEqual(len(bench), 1, "exactly one lane_bench.py call")
        self.assertGreater(bench[0], max(daily), "lane_bench.py must run after the final build_daily.py")
        self.assertIn('"$PAGE/handoff/daily.csv"', lines[bench[0]])


class RefreshSymlinkGuards(unittest.TestCase):
    def test_refresh_refuses_symlinked_generator_public_and_lane_bench_dirs(self):
        for target in ("public", "research/lane-bench"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as d:
                tmp = Path(d)
                home, src = tmp / "home", tmp / "src"
                acq, page = src / "dashboard-v3-20261031", src / "dashboard-v5-20261031"
                home.mkdir(); acq.mkdir(parents=True); page.mkdir(parents=True)
                marker = tmp / "ran"
                (acq / "refresh.sh").write_text('#!/usr/bin/env bash\nprintf ran > "$MARKER"\nexit 1\n')
                (acq / "refresh.sh").chmod(0o755)
                for name in ("build_v5.py", "check_v5.py", "public_leak_scan.py", "site_shell.py", "codex_daily.py"):
                    (page / name).write_text("")
                git = ["git", "-C", str(page), "-c", "user.name=t", "-c", "user.email=t@x"]
                subprocess.run(git[:3] + ["init", "-q"], check=True)
                subprocess.run(git + ["add", "-A"], check=True)
                subprocess.run(git + ["commit", "-qm", "init"], check=True)
                repo = tmp / "repo"
                (repo / "scripts/token-usage").mkdir(parents=True)
                shutil.copy2(ROOT / "scripts/token-usage/refresh.sh", repo / "scripts/token-usage/refresh.sh")
                outside = tmp / "outside"
                outside.mkdir()
                if target == "public":
                    (page / "public").symlink_to(outside, target_is_directory=True)
                else:
                    (repo / "research").mkdir()
                    (repo / target).symlink_to(outside, target_is_directory=True)
                env = dict(os.environ, HOME=str(home), TOKEN_USAGE_SRC=str(src), MARKER=str(marker))
                p = subprocess.run(["bash", str(repo / "scripts/token-usage/refresh.sh")],
                                   env=env, capture_output=True, text=True)
                self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertFalse(marker.exists(), "refresh ran before refusing the symlinked directory")
                self.assertIn("refusing symlinked", p.stderr)


    def test_refresh_refuses_hardlinked_generator_output(self):
        for name in ("index.html", "data.json"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                tmp = Path(d)
                home, src = tmp / "home", tmp / "src"
                acq, page = src / "dashboard-v3-20261031", src / "dashboard-v5-20261031"
                home.mkdir(); acq.mkdir(parents=True); page.mkdir(parents=True)
                marker = tmp / "ran"
                (acq / "refresh.sh").write_text('#!/usr/bin/env bash\nprintf ran > "$MARKER"\nexit 1\n')
                (acq / "refresh.sh").chmod(0o755)
                for script in ("build_v5.py", "check_v5.py", "public_leak_scan.py", "site_shell.py", "codex_daily.py"):
                    (page / script).write_text("")
                git = ["git", "-C", str(page), "-c", "user.name=t", "-c", "user.email=t@x"]
                subprocess.run(git[:3] + ["init", "-q"], check=True)
                subprocess.run(git + ["add", "-A"], check=True)
                subprocess.run(git + ["commit", "-qm", "init"], check=True)
                repo = tmp / "repo"
                (repo / "scripts/token-usage").mkdir(parents=True)
                shutil.copy2(ROOT / "scripts/token-usage/refresh.sh", repo / "scripts/token-usage/refresh.sh")
                (page / "public").mkdir()
                victim = tmp / "victim"
                victim.write_text("untouched\n")
                os.link(victim, page / "public" / name)
                env = dict(os.environ, HOME=str(home), TOKEN_USAGE_SRC=str(src), MARKER=str(marker))
                p = subprocess.run(["bash", str(repo / "scripts/token-usage/refresh.sh")],
                                   env=env, capture_output=True, text=True)
                self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertFalse(marker.exists(), "refresh ran before refusing the hardlinked output")
                self.assertIn("refusing hardlinked generator output", p.stderr)

    def test_refresh_refuses_newline_spoofed_symlinked_handoff(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            home, src = tmp / "home", tmp / "src"
            acq, page = src / "dashboard-v3-20261031", src / "dashboard-v5-20261031"
            home.mkdir(); acq.mkdir(parents=True); page.mkdir(parents=True)
            marker = tmp / "ran"
            (acq / "refresh.sh").write_text('#!/usr/bin/env bash\nprintf ran > "$MARKER"\nexit 1\n')
            (acq / "refresh.sh").chmod(0o755)
            for name in ("build_v5.py", "check_v5.py", "public_leak_scan.py", "site_shell.py", "codex_daily.py"):
                (page / name).write_text("")
            git = ["git", "-C", str(page), "-c", "user.name=t", "-c", "user.email=t@x"]
            subprocess.run(git[:3] + ["init", "-q"], check=True)
            subprocess.run(git + ["add", "-A"], check=True)
            subprocess.run(git + ["commit", "-qm", "init"], check=True)
            repo = tmp / "repo"
            (repo / "scripts/token-usage").mkdir(parents=True)
            shutil.copy2(ROOT / "scripts/token-usage/refresh.sh", repo / "scripts/token-usage/refresh.sh")
            real = page / "handoff\n"
            real.mkdir()
            (page / "handoff").symlink_to(real, target_is_directory=True)
            env = dict(os.environ, HOME=str(home), TOKEN_USAGE_SRC=str(src), MARKER=str(marker))
            p = subprocess.run(["bash", str(repo / "scripts/token-usage/refresh.sh")],
                               env=env, capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertFalse(marker.exists(), "refresh ran before refusing the symlinked handoff dir")
            self.assertIn("refusing symlinked handoff dir", p.stderr)

    def test_refresh_refuses_newline_spoofed_symlinked_acq_and_page(self):
        for target, message in (("acq", "refusing acquisition dir"), ("page", "refusing generator dir")):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as d:
                tmp = Path(d)
                home, src = tmp / "home", tmp / "src"
                acq, page = src / "dashboard-v3-20261031", src / "dashboard-v5-20261031"
                home.mkdir(); src.mkdir()
                marker = tmp / "ran"
                if target == "acq":
                    real = src / "dashboard-v3-20261031\n"
                    real.mkdir()
                    (real / "refresh.sh").write_text('#!/usr/bin/env bash\nprintf ran > "$MARKER"\nexit 1\n')
                    (real / "refresh.sh").chmod(0o755)
                    acq.symlink_to(real, target_is_directory=True)
                    page.mkdir()
                else:
                    real = src / "dashboard-v5-20261031\n"
                    real.mkdir()
                    page.symlink_to(real, target_is_directory=True)
                    acq.mkdir()
                    (acq / "refresh.sh").write_text('#!/usr/bin/env bash\nprintf ran > "$MARKER"\nexit 1\n')
                    (acq / "refresh.sh").chmod(0o755)
                repo = tmp / "repo"
                (repo / "scripts/token-usage").mkdir(parents=True)
                shutil.copy2(ROOT / "scripts/token-usage/refresh.sh", repo / "scripts/token-usage/refresh.sh")
                env = dict(os.environ, HOME=str(home), TOKEN_USAGE_SRC=str(src), MARKER=str(marker))
                p = subprocess.run(["bash", str(repo / "scripts/token-usage/refresh.sh")],
                                   env=env, capture_output=True, text=True)
                self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertFalse(marker.exists(), "refresh ran before refusing the symlinked source dir")
                self.assertIn(message, p.stderr)


class DatasetJsonLd(unittest.TestCase):
    def test_dataset_ld_added_with_only_existing_data_files(self):
        import found
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            page = root / "research/lane-bench"
            page.mkdir(parents=True)
            (page / "data.json").write_text('{"as_of": "2026-12-31"}', encoding="utf-8")
            (page / "index.html").write_text(
                '<!doctype html><html><head><title>Lane bench — ChimericLabs</title>'
                '<meta name="description" content="lane description">'
                '<meta property="article:modified_time" content="2026-12-30">'
                '<script type="application/ld+json" id="seo-ld">{"@type":"Article"}</script>'
                '</head><body></body></html>', encoding="utf-8")
            found.apply_cmd(root, "https://example.test/", None)
            found.apply_cmd(root, "https://example.test/", None)
            text = (page / "index.html").read_text(encoding="utf-8")
            self.assertEqual(text.count('id="dataset-ld"'), 1)
            blocks = re.findall(r'<script type="application/ld\+json" id="dataset-ld">(.*?)</script>', text)
            ld = json.loads(blocks[0])
            self.assertEqual(ld["@type"], "Dataset")
            self.assertEqual(ld["name"], "Lane bench")
            self.assertEqual(ld["description"], "lane description")
            self.assertEqual(ld["url"], "https://example.test/research/lane-bench/")
            self.assertEqual(ld["creator"]["name"], "ChimericLabs")
            self.assertEqual(ld["dateModified"], "2026-12-30")
            self.assertEqual([d["contentUrl"] for d in ld["distribution"]],
                             ["https://example.test/research/lane-bench/data.json"])
            self.assertEqual(ld["distribution"][0]["encodingFormat"], "application/json")


if __name__ == "__main__":
    unittest.main()
