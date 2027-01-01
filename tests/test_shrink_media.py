#!/usr/bin/env python3
"""Cache hit and miss paths for scripts/shrink_media.py. Run: python3 -m unittest tests/test_shrink_media.py"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import shrink_media as sm  # noqa: E402


def fake_run(cmd, **kwargs):
    if cmd[0] == "ffprobe":
        return mock.Mock(returncode=0, stdout="1080\n1.0\n", stderr="")
    if cmd[0] == "ffmpeg":
        Path(cmd[-1]).write_bytes(b"small" * 20)
        return mock.Mock(returncode=0, stdout="", stderr="")
    raise AssertionError(cmd)


class ShrinkMediaCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.site = root / "_site"
        self.site.mkdir()
        self.cache = root / "cache"
        self.video = self.site / "clip.mp4"
        self.video.write_bytes(b"original" * 50000)

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self):
        with mock.patch.object(sm.shutil, "which", return_value="/usr/bin/ffmpeg"), \
             mock.patch.object(sm.subprocess, "run", side_effect=fake_run) as run:
            sm.main([str(self.site), "--cache-dir", str(self.cache)])
        return run.call_args_list

    def test_miss_encodes_and_caches_then_hit_skips_ffmpeg(self):
        calls = self.run_main()
        self.assertEqual([c.args[0][0] for c in calls], ["ffprobe", "ffmpeg"])
        self.assertEqual(self.video.read_bytes(), b"small" * 20)
        cached = list(self.cache.glob("*.mp4"))
        self.assertEqual(len(cached), 1)
        self.assertEqual(cached[0].read_bytes(), b"small" * 20)

        self.video.write_bytes(b"original" * 50000)
        calls = self.run_main()
        self.assertEqual(calls, [])
        self.assertEqual(self.video.read_bytes(), b"small" * 20)

    def test_changed_source_misses_cache(self):
        self.run_main()
        self.video.write_bytes(b"changed!" * 50000)
        calls = self.run_main()
        self.assertEqual([c.args[0][0] for c in calls], ["ffprobe", "ffmpeg"])
        self.assertEqual(len(list(self.cache.glob("*.mp4"))), 2)
        self.assertEqual(self.video.read_bytes(), b"small" * 20)


if __name__ == "__main__":
    unittest.main()
