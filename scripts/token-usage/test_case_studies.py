import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
with mock.patch.object(sys, "argv", ["case_studies.py", "unused"]):
    import case_studies  # noqa: E402


class Moved(unittest.TestCase):
    def test_direction_word_follows_the_sign(self):
        self.assertEqual(case_studies.moved(415417869, 2337689237), "rose 463%")
        self.assertEqual(case_studies.moved(200, 150), "fell 25%")


if __name__ == "__main__":
    unittest.main()
