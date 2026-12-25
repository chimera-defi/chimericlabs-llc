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
        total = DATA["composition"]["claude"]["total"] + DATA["composition"]["codex"]["total"] + 3_000_000_000
        assert f"<b>{front_page.big(total)} tokens</b> across all providers" in text
        assert "Claude raw tokens by project" in text and "Session tooling" in text
        assert '<p class="seal-line">' in text and 'href="../claudefolio/"' in text

    def test_numbers_follow_the_data_and_sections_keep_their_ids(self):
        d = copy.deepcopy(DATA)
        d["composition"]["claude"]["total"] = 70_000_000_000
        d["audit"]["subagent"]["percent"] = 12.3
        text = front_page.build(d, DEEPSEEK)
        assert "70.0B" in text and "12.3%" in text and "87.7%" in text
        ids = re.findall(r'<section class="part" id="([^"]+)"', text)
        assert ids == ["hero", "composition", "sessions", "model-weeks", "changes", "method", "sources"]
        assert re.findall(r'<li><a href="#([^"]+)"', text) == ids
        assert not re.search(r"<details[^>]*\bopen\b", text)
        assert "location.replace('data.html' + location.hash)" in text

    def test_deepseek_total_and_last_seven_days(self):
        end = DATA["last7"]["end"]
        after = date.fromisoformat(end) + timedelta(days=1)  # the data refresh moves the window daily
        text = front_page.regions(DATA, {"2026-12-15": 2_000_000_000, end: 9_000_000_000, after.isoformat(): 500_000_000})["how-much"]
        assert f"<small>15 Dec to {after.day} Dec 2026</small></th><td><b>11.5B</b>" in text
        assert "Of Claude, Codex and DeepSeek, DeepSeek used the most in the last seven full days: 9.0B." in text  # only the day inside the window
        assert "Of Claude, Codex and DeepSeek, Claude used the most" in front_page.regions(DATA, {end: 1})["how-much"]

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

    def test_refresh_builds_it_after_data_json_is_final(self):
        text = (ROOT / "scripts/token-usage/refresh.sh").read_text(encoding="utf-8")
        assert text.index("fable_callers.py\" \"$PAGE/handoff/fable_callers.json\" --reuse") < text.index("front_page.py\"")
        assert text.index("handoff/daily.csv\" \"$PAGE/handoff/monthly.csv") < text.index("front_page.py\"")
        assert "token-usage/index.html" not in text
        subprocess.run(["bash", "-n", str(ROOT / "scripts/token-usage/refresh.sh")], check=True)


if __name__ == "__main__":
    unittest.main()
