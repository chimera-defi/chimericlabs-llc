"""The token-usage front page: numbers come from the data, old links forward, a broken claim stops the build."""
import copy
import json
import re
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/token-usage")]
import front_page  # noqa: E402

PAGE = ROOT / "research/token-usage/index.html"
DATA = json.loads(PAGE.with_name("data.json").read_text(encoding="utf-8"))
DEEPSEEK = front_page.deepseek_days(PAGE.with_name("daily.csv"))
OTHERS = front_page.other_tokens(PAGE.with_name("daily.csv"))


class TokenFrontPage(unittest.TestCase):
    def test_committed_page_matches_data(self):
        assert front_page.same(PAGE.read_text(encoding="utf-8"), front_page.build(DATA, DEEPSEEK, OTHERS))

    def test_totals_projects_and_sealed_looks_stay_on_the_page(self):
        text = front_page.build(DATA, {"2026-12-15": 2_000_000_000}, 1_000_000_000)
        claude = front_page.deepseek_days(PAGE.with_name("daily.csv"), "tokens_claude")
        total = (sum(n for day, n in claude.items() if day >= DATA["claude_measured"]["from"])
                 + sum(front_page.deepseek_days(PAGE.with_name("daily.csv"), "tokens_codex").values()) + 3_000_000_000)
        assert f"<b>{front_page.big(total)} tokens</b> across all providers" in text
        assert "Claude raw tokens by project" in text and "Session tooling" in text
        assert '<p class="seal-line">' in text and 'href="../claudefolio/"' in text

    def test_commits_by_project_donut_is_on_the_front_page(self):
        section = front_page.regions(DATA, DEEPSEEK)["how-much"]
        assert '<figure class="article-chart article-donut">' in section
        assert "Commits by project since October 2025" in section

    def test_donut_aria_label_keeps_the_exact_total(self):
        block = front_page.project_donut.block()
        aria = re.search(r'aria-label="([^"]*)"', block).group(1)
        assert re.search(r'\d{1,3}(?:,\d{3})+ in all', aria), aria
        assert re.search(r'class="donut-total">\d+\.\dK<', block)

    def test_numbers_follow_the_data_and_sections_keep_their_ids(self):
        d = copy.deepcopy(DATA)
        d["audit"]["subagent"]["percent"] = 12.3
        text = front_page.build(d, DEEPSEEK, claude_days={"2026-09-15": 900_000_000_000})  # above the live ledger total
        assert "900.0B" in text and "12.3%" in text and "87.7%" in text
        ids = re.findall(r'<section class="part" id="([^"]+)"', text)
        assert ids == ["hero", "composition", "sessions", "model-weeks", "changes", "method", "sources"]
        assert re.findall(r'<li><a href="#([^"]+)"', text) == ids
        assert not re.search(r"<details[^>]*\bopen\b", text)
        assert "location.replace('data.html' + location.hash)" in text

    def test_deepseek_total_and_last_seven_days(self):
        end = DATA["last7"]["end"]
        after = date.fromisoformat(end) + timedelta(days=1)  # the data refresh moves the window daily
        d = copy.deepcopy(DATA)
        claude = {"2026-09-15": 100_000_000_000, end: 2_000_000_000}  # live values move daily
        days = {"claude_days": claude, "codex_days": {end: 1_000_000_000}}
        text = front_page.regions(d, {"2026-12-15": 2_000_000_000, end: 9_000_000_000, after.isoformat(): 500_000_000}, **days)["how-much"]
        assert f"<small>15 Dec to {after.day} {after:%b} {after.year}</small></th><td><b>11.5B</b>" in text
        assert "Of Claude, Codex and DeepSeek, DeepSeek used the most in the last seven full days: 9.0B." in text  # only the day inside the window
        assert "Of Claude, Codex and DeepSeek, Claude used the most" in front_page.regions(d, {end: 1}, **days)["how-much"]

    def test_model_week_is_the_last_one_with_seven_days(self):
        d = copy.deepcopy(DATA)
        d["last7"]["end"] = "2026-12-19"  # the week of 14 Dec has one day to go
        assert "week of 7 Dec 2026" in front_page.regions(d, DEEPSEEK)["which-model"]

    def test_a_lead_sentence_the_data_no_longer_supports_stops_the_build(self):
        for field in ("reread", "late"):
            with self.subTest(field):
                d = copy.deepcopy(DATA)
                if field == "reread":
                    d["claude_ledger_composition"]["cache_read"] = 1
                else:
                    d["audit"]["after_hour_2"]["percent"] = 41.0
                with self.assertRaisesRegex(ValueError, "lead sentence"):
                    front_page.regions(d, DEEPSEEK)

    def test_deepseek_days_accepts_float_token_counts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            daily = Path(tmp) / "daily.csv"
            daily.write_text("date,tokens_deepseek\n2026-12-15,2000000000.0\n2026-12-16,0\n", encoding="utf-8")
            assert front_page.deepseek_days(daily) == {"2026-12-15": 2_000_000_000}

    def test_non_finite_token_count_is_refused_cleanly(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            daily = Path(tmp) / "daily.csv"
            daily.write_text("date,tokens_deepseek\n2026-12-15,inf\n", encoding="utf-8")
            p = subprocess.run([sys.executable, str(ROOT / "scripts/token-usage/front_page.py"),
                                "--daily", str(daily), "--check"], capture_output=True, text=True)
            assert p.returncode != 0 and "Traceback" not in p.stderr
            assert "not a finite token count" in p.stderr

    def test_weekly_sums_match_daily_columns(self):
        import csv
        weekly = front_page.weekly_totals(PAGE.with_name("daily.csv"))
        with PAGE.with_name("daily.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        for key, col in (("claude", "tokens_claude"), ("codex", "tokens_codex"), ("deepseek", "tokens_deepseek")):
            assert sum(w[key] for w in weekly["weeks"]) == sum(int(float(r[col] or 0)) for r in rows)
        assert sum(w["others"] for w in weekly["weeks"]) == sum(
            int(float(r[c] or 0)) for r in rows for c in front_page.OTHER_COLUMNS)

    def test_no_total_prints_as_zero_millions(self):
        assert [front_page.big(n) for n in (0, 21_693, 50_000)] == ["0", "<0.1M", "0.1M"]

    def test_weekly_chart_is_static_with_legend_table_and_mismatch_caption(self):
        weekly = front_page.weekly_totals(PAGE.with_name("daily.csv"), "2026-07-10")
        html = front_page.regions(DATA, DEEPSEEK, OTHERS, weekly)["how-much"]
        assert html.index("<h2>") < html.index("week-chart") < html.index('class="bars"')
        assert "are recovered records" in html and "not in the totals below" in html
        assert "logs are missing" in html
        monday = date.fromisoformat(weekly["weeks"][-1]["week"])
        for days, text in ((5, "The last week is partial (to "), (6, "The last week ends ")):   # live data ends on any weekday, so set it
            shown = front_page.regions(DATA, DEEPSEEK, OTHERS, {**weekly, "last_date": (monday + timedelta(days=days)).isoformat()})["how-much"]
            assert text in shown and ("(partial)" in shown) == (days == 5)
        assert "<details class=\"week-table\"><summary>Weekly values</summary>" in html
        assert "var(--data-claude)" in html and "var(--data-pipeline)" in html and "var(--ds-muted)" in html
        assert "<script" not in html and "canvas" not in html.lower()
        assert all(date.fromisoformat(w["week"]).weekday() == 0 for w in weekly["weeks"])
        last = date.fromisoformat(weekly["last_date"])
        assert 0 <= (last - date.fromisoformat(weekly["weeks"][-1]["week"])).days < 7

    def test_a_missing_week_shows_dashes_not_zero_for_unmeasured_providers(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            daily = Path(tmp) / "daily.csv"
            daily.write_text("date,tokens_claude,tokens_codex,claude_token_status,codex_token_status\n"
                             "2026-01-05,100,10,measured,measured\n"
                             "2026-01-19,200,20,measured,measured\n", encoding="utf-8")
            weekly = front_page.weekly_totals(daily)
        missing = next(w for w in weekly["weeks"] if w["week"] == "2026-01-12")
        assert missing["gap"] and missing["unmeasured"] == {"claude": True, "codex": True}
        html = front_page.weekly_chart(weekly, "0000")
        assert '<th scope="row">12 Jan</th><td>–</td><td>–</td>' in html

    def test_weekly_gap_sentence_is_omitted_when_there_are_no_gaps(self):
        weekly = front_page.weekly_totals(PAGE.with_name("daily.csv"))
        for w in weekly["weeks"]:
            w["gap"] = False
        weekly["gaps"] = False
        html = front_page.regions(DATA, DEEPSEEK, OTHERS, weekly)["how-much"]
        assert "logs are missing" not in html

    def test_refresh_builds_it_after_data_json_is_final(self):
        text = (ROOT / "scripts/token-usage/refresh.sh").read_text(encoding="utf-8")
        assert text.index("fable_callers.py\" \"$PAGE/handoff/fable_callers.json\" --reuse") < text.index("front_page.py\"")
        assert text.index("handoff/daily.csv\" \"$PAGE/handoff/monthly.csv") < text.index("front_page.py\"")
        assert "token-usage/index.html" not in text
        subprocess.run(["bash", "-n", str(ROOT / "scripts/token-usage/refresh.sh")], check=True)


if __name__ == "__main__":
    unittest.main()
