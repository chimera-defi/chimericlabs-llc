#!/usr/bin/env python3
"""Run: python3 -m unittest tests/test_agent_speed_page.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_agent_speed_page as page  # noqa: E402


class Frontier(unittest.TestCase):
    def test_tied_full_pass_points_are_both_kept(self):
        points = [(1.0, 1.0, "a", True), (1.0, 1.0, "b", True), (2.0, 2.0, "c", True)]
        self.assertEqual(page.frontier(points), [(1.0, 1.0, "a"), (1.0, 1.0, "b")])


class Providers(unittest.TestCase):
    def test_last_seven_days_are_summed_by_provider_and_model(self):
        row = lambda date, model, jobs, good: {"date": date, "provider": "P", "model": model, "jobs": str(jobs), "good_jobs": str(good)}
        table = page.providers([row("2026-12-23", "swe-2-1", 500, 0), row("2026-12-24", "swe-2-1", 100, 50),
                                row("2026-12-30", "swe-2-1-max", 100, 100), row("2026-12-30", "x", 9, 9)])
        self.assertIn("24 Dec to 30 Dec", table)
        self.assertIn("P, SWE</th><td><b>50%</b></td><td>100</td>", table)
        self.assertIn("P, SWE Max</th><td><b>100%</b></td><td>100</td>", table)
        self.assertIn("1 with under 100 jobs", table)


if __name__ == "__main__":
    unittest.main()
