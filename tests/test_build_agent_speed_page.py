import pathlib
import re
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import build_agent_speed_page as page  # noqa: E402


class ScatterBounds(unittest.TestCase):
    def test_points_below_the_axis_minimum_stay_inside_the_plot(self):
        eight = {"goose": {"wall": (-50, 0, 0), "cost": (-50, 0, 0), "ok": 1, "n": 1}}
        figure, _ = page.chart(eight)
        points = [(float(cx), float(cy)) for cx, cy in re.findall(r'<circle cx="([^"]+)" cy="([^"]+)"', figure)]
        self.assertTrue(points)
        for cx, cy in points:
            self.assertGreaterEqual(cx, 56)
            self.assertLessEqual(cx, 348)
            self.assertGreaterEqual(cy, 12)
            self.assertLessEqual(cy, 312)


if __name__ == "__main__":
    unittest.main()
