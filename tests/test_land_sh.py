#!/usr/bin/env python3
"""Behavioural tests for scripts/token-usage/land.sh with a temp repo, bare remote and stub gh."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LAND = ROOT / "scripts" / "token-usage" / "land.sh"


class LandSh(unittest.TestCase):
    def git(self, repo, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="tester", GIT_AUTHOR_EMAIL="tester@example.test",
                   GIT_COMMITTER_NAME="tester", GIT_COMMITTER_EMAIL="tester@example.test")
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                              text=True, env=env).stdout.strip()

    def make_repo(self, leak_file=False):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="land-sh-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        home = tmp / "home"
        (home / "workspace").mkdir(parents=True)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        gh_state = tmp / "ghstate"
        gh_state.mkdir()
        remote = tmp / "remote.git"
        self.git(tmp, "init", "--bare", "-q", str(remote))
        repo = tmp / "repo"
        repo.mkdir()
        self.git(repo, "init", "-q", "-b", "main")
        self.git(repo, "config", "user.name", "tester")
        self.git(repo, "config", "user.email", "tester@example.test")
        for d in ("scripts/token-usage", "scripts/data", "research/data", "docs"):
            (repo / d).mkdir(parents=True, exist_ok=True)
        shutil.copy2(LAND, repo / "scripts/token-usage/land.sh")
        (repo / "scripts/token-usage/refresh.sh").write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "mkdir -p research/data\n"
            "case \"${REFRESH_MODE:-write}\" in\n"
            "  write) printf '%s\\n' \"${REFRESH_CONTENT:-value: 1}\" > research/data/refresh.txt ;;\n"
            "  delete-leak) printf 'keep\\n' > research/data/hetzner-notes.txt ;;\n"
            "  write-lane-bench) mkdir -p research/lane-bench; printf '{\"balance_usd\": 999}\\n' > research/lane-bench/data.json ;;\n"
            "esac\n")
        for name in ("scripts/token-usage/restate_drops.py", "scripts/data/check_data.py",
                     "scripts/build_building_page.py", "scripts/build_agent_speed_page.py", "scripts/share.py",
                     "scripts/token-usage/front_page.py"):
            (repo / name).write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n")
        if leak_file:
            (repo / "research/data/hetzner-notes.txt").write_text("hetzner\nkeep\n")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "init")
        self.git(repo, "remote", "add", "origin", str(remote))
        self.git(repo, "push", "-q", "origin", "main")

        gh = bin_dir / "gh"
        gh.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "printf '%s\\n' \"$*\" >> \"$GH_STATE/calls\"\n"
            "case \"${1:-} ${2:-}\" in\n"
            "  'pr create')\n"
            "    if [ \"${GH_CREATE_FAIL:-0}\" = 1 ]; then echo 'create failed' >&2; exit 1; fi\n"
            "    if [ -f \"$GH_STATE/pr\" ]; then echo 'already exists' >&2; exit 1; fi\n"
            "    printf 'https://example.test/pr/1\\n' | tee \"$GH_STATE/pr\"\n"
            "    ;;\n"
            "  'pr view')\n"
            "    [ -f \"$GH_STATE/pr\" ] || { echo 'no pr' >&2; exit 1; }\n"
            "    cat \"$GH_STATE/pr\"\n"
            "    ;;\n"
            "  'pr merge')\n"
            "    if [ \"${GH_FAIL_MERGE:-0}\" = 1 ] && [ ! -f \"$GH_STATE/merge_failed\" ]; then\n"
            "      : > \"$GH_STATE/merge_failed\"; echo 'merge failed' >&2; exit 1\n"
            "    fi\n"
            "    echo merged\n"
            "    ;;\n"
            "  *) echo \"unexpected gh: $*\" >&2; exit 1 ;;\n"
            "esac\n")
        gh.chmod(0o755)
        return tmp, home, bin_dir, gh_state, repo, remote

    def run_land(self, tmp, home, bin_dir, gh_state, repo, **extra):
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ['PATH']}",
                   GH_STATE=str(gh_state), **extra)
        return subprocess.run(["bash", str(repo / "scripts/token-usage/land.sh")], cwd=tmp,
                              env=env, capture_output=True, text=True)

    def refresh_branch(self, remote):
        refs = self.git(remote, "for-each-ref", "--format=%(refname:short)", "refs/heads/data-refresh")
        self.assertTrue(refs, "land.sh did not push a data-refresh branch")
        return refs.splitlines()[0]

    def test_retry_after_failed_merge_fast_forwards_existing_branch(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        first = self.run_land(tmp, home, bin_dir, gh_state, repo,
                              REFRESH_CONTENT="v1", GH_FAIL_MERGE="1")
        self.assertNotEqual(first.returncode, 0, first.stdout + first.stderr)
        branch = self.refresh_branch(remote)
        old_tip = self.git(remote, "rev-parse", branch)
        second = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_CONTENT="v2")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("landed https://example.test/pr/1", second.stdout)
        new_tip = self.git(remote, "rev-parse", branch)
        self.assertNotEqual(new_tip, old_tip)
        self.git(remote, "merge-base", "--is-ancestor", old_tip, new_tip)
        self.assertEqual(self.git(remote, "show", f"{branch}:research/data/refresh.txt"), "v2")

    def test_retry_with_same_content_reuses_existing_commit(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        first = self.run_land(tmp, home, bin_dir, gh_state, repo,
                              REFRESH_CONTENT="v1", GH_FAIL_MERGE="1")
        self.assertNotEqual(first.returncode, 0, first.stdout + first.stderr)
        branch = self.refresh_branch(remote)
        old_tip = self.git(remote, "rev-parse", branch)
        second = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_CONTENT="v1")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("landed https://example.test/pr/1", second.stdout)
        self.assertEqual(self.git(remote, "rev-parse", branch), old_tip)

    def test_retry_after_failed_pr_create_lands_existing_branch(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        first = self.run_land(tmp, home, bin_dir, gh_state, repo,
                              REFRESH_CONTENT="v1", GH_CREATE_FAIL="1")
        self.assertNotEqual(first.returncode, 0, first.stdout + first.stderr)
        branch = self.refresh_branch(remote)
        old_tip = self.git(remote, "rev-parse", branch)
        second = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_CONTENT="v1")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("landed https://example.test/pr/1", second.stdout)
        self.assertEqual(self.git(remote, "rev-parse", branch), old_tip)

    def test_rewritten_remote_branch_still_lands(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        first = self.run_land(tmp, home, bin_dir, gh_state, repo,
                              REFRESH_CONTENT="v1", GH_FAIL_MERGE="1")
        self.assertNotEqual(first.returncode, 0, first.stdout + first.stderr)
        branch = self.refresh_branch(remote)
        main_tip = self.git(remote, "rev-parse", "main")
        self.git(remote, "update-ref", f"refs/heads/{branch}", main_tip)
        second = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_CONTENT="v2")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("landed https://example.test/pr/1", second.stdout)
        new_tip = self.git(remote, "rev-parse", branch)
        self.assertNotEqual(new_tip, main_tip)
        self.assertEqual(self.git(remote, "show", f"{branch}:research/data/refresh.txt"), "v2")

    def test_deleting_leak_string_and_header_path_is_allowed(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo(leak_file=True)
        result = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_MODE="delete-leak")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("landed https://example.test/pr/1", result.stdout)
        branch = self.refresh_branch(remote)
        self.assertEqual(self.git(remote, "show", f"{branch}:research/data/hetzner-notes.txt"), "keep")

    def test_poisoned_existing_branch_is_refused_before_running_its_scripts(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        day = subprocess.check_output(["date", "-u", "+%F"], text=True).strip()
        branch = f"data-refresh/{day}"
        marker = tmp / "ran"
        self.git(repo, "checkout", "-q", "-b", branch)
        (repo / "scripts/token-usage/refresh.sh").write_text(
            f'#!/usr/bin/env bash\n: > "{marker}"\nexit 0\n')
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "poison")
        self.git(repo, "push", "-q", "origin", branch)
        self.git(repo, "checkout", "-q", "main")
        self.git(repo, "branch", "-q", "-D", branch)
        result = self.run_land(tmp, home, bin_dir, gh_state, repo)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(marker.exists(), "land.sh executed scripts from the reused branch")
        self.assertIn("reused branch has files outside", result.stdout + result.stderr)

    def test_added_leak_string_is_still_refused(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        result = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_CONTENT="hetzner")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing: leak string in the staged diff", result.stdout + result.stderr)
        self.assertFalse(self.git(remote, "for-each-ref", "refs/heads/data-refresh"))

    def test_reused_branch_private_lane_bench_field_is_refused(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        day = subprocess.check_output(["date", "-u", "+%F"], text=True).strip()
        branch = f"data-refresh/{day}"
        self.git(repo, "checkout", "-q", "-b", branch)
        (repo / "research/lane-bench").mkdir(parents=True, exist_ok=True)
        (repo / "research/lane-bench/data.json").write_text('{"balance": 999}\n')
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "poison")
        self.git(repo, "push", "-q", "origin", branch)
        self.git(repo, "checkout", "-q", "main")
        self.git(repo, "branch", "-q", "-D", branch)
        result = self.run_land(tmp, home, bin_dir, gh_state, repo)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("refusing: private field in lane-bench data", result.stdout + result.stderr)
        self.assertNotIn("landed", result.stdout)


    def test_reused_branch_private_lane_bench_field_variants_refused(self):
        for content in ('{"balance_usd": 999}\n', '{"Balance": 999}\n'):
            with self.subTest(content=content):
                tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
                day = subprocess.check_output(["date", "-u", "+%F"], text=True).strip()
                branch = f"data-refresh/{day}"
                self.git(repo, "checkout", "-q", "-b", branch)
                (repo / "research/lane-bench").mkdir(parents=True, exist_ok=True)
                (repo / "research/lane-bench/data.json").write_text(content)
                self.git(repo, "add", "-A")
                self.git(repo, "commit", "-q", "-m", "poison")
                self.git(repo, "push", "-q", "origin", branch)
                self.git(repo, "checkout", "-q", "main")
                self.git(repo, "branch", "-q", "-D", branch)
                result = self.run_land(tmp, home, bin_dir, gh_state, repo)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("refusing: private field in lane-bench data", result.stdout + result.stderr)
                self.assertNotIn("landed", result.stdout)

    def test_fresh_branch_private_lane_bench_field_variant_refused(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        result = self.run_land(tmp, home, bin_dir, gh_state, repo, REFRESH_MODE="write-lane-bench")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("refusing: private field in lane-bench data", result.stdout + result.stderr)
        self.assertFalse(self.git(remote, "for-each-ref", "refs/heads/data-refresh"))

    def test_reused_branch_quoted_quota_word_in_prose_is_allowed(self):
        tmp, home, bin_dir, gh_state, repo, remote = self.make_repo()
        day = subprocess.check_output(["date", "-u", "+%F"], text=True).strip()
        branch = f"data-refresh/{day}"
        self.git(repo, "checkout", "-q", "-b", branch)
        (repo / "research/lane-bench").mkdir(parents=True, exist_ok=True)
        (repo / "research/lane-bench/data.json").write_text('{"notes": ["quota"]}\n')
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "notes")
        self.git(repo, "push", "-q", "origin", branch)
        self.git(repo, "checkout", "-q", "main")
        self.git(repo, "branch", "-q", "-D", branch)
        result = self.run_land(tmp, home, bin_dir, gh_state, repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("landed https://example.test/pr/1", result.stdout)


if __name__ == "__main__":
    unittest.main()
