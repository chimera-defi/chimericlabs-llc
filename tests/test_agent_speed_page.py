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


if __name__ == "__main__":
    unittest.main()
