"""Regression test for shrink keeping the original bytes' format. Run: uv run --with numpy python -m unittest tests.test_games_split"""
import importlib.util
import pathlib
import struct
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_split():
    path = ROOT / "games" / "split.py"
    spec = importlib.util.spec_from_file_location("games_split_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checkerboard_png(w=300, h=300):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    rows = [b"\0" + bytes(((x + y) & 1) * 255 for x in range(w)) for y in range(h)]
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
            + chunk(b"IEND", b""))


class GamesSplitShrink(unittest.TestCase):
    def test_unsaved_reencode_keeps_png_extension(self):
        split = load_split()
        split.ffmpeg = lambda data, *args: data  # saves nothing; CI has no ffmpeg
        data = checkerboard_png()
        self.assertEqual(split.shrink(data, "png"), (data, "png"))

    def test_saved_reencode_is_labelled_webp(self):
        split = load_split()
        split.ffmpeg = lambda data, *args: b"RIFF"
        self.assertEqual(split.shrink(checkerboard_png(), "png"), (b"RIFF", "webp"))


if __name__ == "__main__":
    unittest.main()
