"""The Controls specimen card must scale to the device width like the other standalone cards. Run: python3 -m unittest tests/test_controls_card.py"""
import pathlib
import unittest

CARD = pathlib.Path(__file__).resolve().parents[1] / "design-system/guidelines/controls.card.html"


class ControlsCard(unittest.TestCase):
    def test_declares_responsive_viewport(self):
        html = CARD.read_text(encoding="utf-8")
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', html)
        self.assertIn('class="seg"', html)
        self.assertIn('class="btn btn-primary"', html)


if __name__ == "__main__":
    unittest.main()
