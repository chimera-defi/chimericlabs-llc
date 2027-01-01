#!/usr/bin/env python3
"""Long-prompt sentence when no service beats OpenRouter. Run: python3 -m unittest tests/test_build_meshproof.py"""
import copy
import sys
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


if __name__ == "__main__":
    unittest.main()
