#!/usr/bin/env python3
"""page_dates reads CSV dates that are quoted or have no header. Run: python3 -m pytest tests/test_page_dates.py"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "page_dates.py"


class CsvDates(unittest.TestCase):
    def test_single_row_and_quoted_csv_dates(self):
        files = {
            'token-usage/data.json': '{"data_through": "2026-12-31"}',
            'building/charts-data.json': '{"data_through": "2026-12-31"}',
            'lane-bench/data.json': '{"as_of": "2026-12-31"}',
            'data/swarm_daily.csv': '"2026-12-31",jobs\n',
            'data/prices.csv': 'read_utc,service\n"2026-12-31T07:00Z",x\n',
            'agent-swarm-map/data/flow.js': 'window.FLOW={"as_of":"2026-12-31"}',
        }
        with tempfile.TemporaryDirectory() as tmp:
            for rel, text in files.items():
                path = Path(tmp) / 'research' / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding='utf-8')
            done = subprocess.run([sys.executable, str(SCRIPT), tmp], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('routers/, agent-swarm-speed/ (jobs)    2026-12-31', done.stdout)
        self.assertIn('routers/, inference-prices/ (prices)   2026-12-31T07:00Z', done.stdout)


if __name__ == '__main__':
    unittest.main()
