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
        data = checkerboard_png()
        out, ext = split.shrink(data, "png")
        if out == data:
            self.assertEqual(ext, "png")
            self.assertTrue(out.startswith(b"\x89PNG\r\n\x1a\n"))
        else:
            self.assertEqual(ext, "webp")
            self.assertTrue(out.startswith(b"RIFF") and out[8:12] == b"WEBP")


if __name__ == "__main__":
    unittest.main()
