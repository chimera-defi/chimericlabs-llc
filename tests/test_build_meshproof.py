#!/usr/bin/env python3
"""Long-prompt sentence when no service beats OpenRouter. Run: python3 -m unittest tests/test_build_meshproof.py"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]

import build_meshproof as bm  # noqa: E402


class NoLongPromptWinner(unittest.TestCase):
    def test_sections_render_when_nothing_beats_openrouter_on_long_prompts(self):
        data = copy.deepcopy(bm.data)
        for p in data["projects"]:
            if p["name"] != "OpenRouter" and p.get("price"):
                p["price"]["in"] *= 10
                p["price"]["out"] *= 10
        with mock.patch.object(bm, "data", data):
            answer = "\n".join(bm.block_answer())
            chart = "\n".join(bm.block_chart())
        self.assertIn("none beat OpenRouter", answer)
        self.assertIn("none beat OpenRouter", chart)


class MissingStarts(unittest.TestCase):
    def test_lane_row_with_no_starts_renders_na(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "research/lane-bench/lane_bench.tsv"
            path.parent.mkdir(parents=True)
            path.write_text("kind\tlane\tstarts\tok\ttimeouts\tfails\tquota\tdone_pct\tcommit_pct\tlanded\tmedian_s\tp90_s\n"
                            "work\tfree\t-\t0\t0\t0\t0\t-\t-\t0\t-\t-\n", encoding="utf-8")
            with mock.patch.object(bm, "repo", Path(tmp)):
                rows = bm.lane_bench_rows("work")
        self.assertEqual(len(rows), 1)
        self.assertIn("<td>n/a</td>", rows[0])
        self.assertNotIn("n &lt; 20", rows[0])


class MissingDonePct(unittest.TestCase):
    def test_lane_findings_omits_finished_clause_when_done_pct_is_dash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "research/lane-bench/lane_bench.tsv"
            path.parent.mkdir(parents=True)
            path.write_text("kind\tlane\tstarts\tok\ttimeouts\tfails\tquota\tdone_pct\tcommit_pct\tlanded\tmedian_s\tp90_s\n"
                            "work\tdeepseek\t25\t0\t0\t0\t0\t-\t-\t5\t-\t-\n", encoding="utf-8")
            with mock.patch.object(bm, "repo", Path(tmp)):
                lines = bm.lane_findings()
        self.assertEqual(lines, ["<li>DeepSeek landed the most work briefs, 5.</li>"])


class BlankLaneCells(unittest.TestCase):
    def test_lane_row_with_blank_cells_renders_na(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "research/lane-bench/lane_bench.tsv"
            path.parent.mkdir(parents=True)
            path.write_text("kind\tlane\tstarts\tok\ttimeouts\tfails\tquota\tdone_pct\tcommit_pct\tlanded\tmedian_s\tp90_s\n"
                            "work\tfree\t\t0\t0\t0\t0\t\t\t\t\t\n", encoding="utf-8")
            with mock.patch.object(bm, "repo", Path(tmp)):
                rows = bm.lane_bench_rows("work")
        self.assertEqual(len(rows), 1)
        self.assertIn("<td>n/a</td><td>n/a</td><td>n/a</td><td>n/a</td><td>n/a</td><td>n/a</td>", rows[0])
        self.assertNotIn("n &lt; 20", rows[0])


class NoCheaperOffers(unittest.TestCase):
    def test_price_lede_renders_when_no_offer_beats_list(self):
        data = copy.deepcopy(bm.data)
        for r in data["prices"] + data["crossovers"]:
            r["offerUSD"] = list(r["listUSD"])
        with mock.patch.object(bm, "data", data):
            lede = "\n".join(bm.block_price_lede())
        self.assertIn("cheaper on 0 of the", lede)
        self.assertNotIn("The gap was", lede)


if __name__ == "__main__":
    unittest.main()
