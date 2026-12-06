"""The Claude listing's screenshots are what the directory accepts.

Claude's directory takes three to five PNG screenshots of a connector's
in-chat views, each at least 1000 pixels wide. The files are committed under
assets/screenshots/, so a missing, extra or undersized one fails here before
anyone uploads it.
"""

import struct
import unittest
from pathlib import Path

SHOTS = Path(__file__).resolve().parents[1] / "assets" / "screenshots"
PNG = b"\x89PNG\r\n\x1a\n"


def png_size(path):
    data = path.read_bytes()[:24]
    if data[:8] != PNG or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


class ScreenshotTests(unittest.TestCase):
    def test_three_to_five_pngs(self):
        files = sorted(SHOTS.iterdir())
        self.assertTrue(3 <= len(files) <= 5, [f.name for f in files])
        for path in files:
            self.assertEqual(path.suffix, ".png", path.name)
            self.assertFalse(path.is_symlink(), path.name)

    def test_each_is_a_png_at_least_1000_pixels_wide(self):
        for path in sorted(SHOTS.glob("*.png")):
            size = png_size(path)
            self.assertIsNotNone(size, f"{path.name} is not a PNG")
            width, height = size
            self.assertGreaterEqual(width, 1000, path.name)
            self.assertGreater(height, 0, path.name)


if __name__ == "__main__":
    unittest.main()
