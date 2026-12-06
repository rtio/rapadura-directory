"""The Claude listing's screenshots are what the directory accepts.

Claude's directory takes three to five PNG screenshots of a connector's
in-chat views, each at least 1000 pixels wide. The files are committed under
assets/screenshots/, so a missing, extra or undersized one fails here before
anyone uploads it.
"""

import struct
import zlib
import unittest
from pathlib import Path

SHOTS = Path(__file__).resolve().parents[1] / "assets" / "screenshots"
PNG = b"\x89PNG\r\n\x1a\n"


CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def png_size(data):
    """The width and height of a whole, readable PNG, or None.

    Every chunk's CRC is checked, IHDR comes first, IEND last with nothing
    after it, and the image data inflates to exactly the rows IHDR declares,
    so a file cut short anywhere is refused.
    """
    if data[:8] != PNG:
        return None
    pos, chunks, idat = 8, [], b""
    while pos + 12 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        crc = data[pos + 8 + length:pos + 12 + length]
        if len(body) != length or len(crc) != 4 or zlib.crc32(kind + body) != struct.unpack(">I", crc)[0]:
            return None
        chunks.append((kind, body))
        if kind == b"IDAT":
            idat += body
        pos += 12 + length
        if kind == b"IEND":
            break
    if pos != len(data) or not chunks or chunks[0][0] != b"IHDR" or chunks[-1][0] != b"IEND" or not idat:
        return None
    width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
    if width == 0 or height == 0 or color not in CHANNELS:
        return None
    try:
        pixels = zlib.decompress(idat)
    except zlib.error:
        return None
    if interlace == 0 and len(pixels) != height * (1 + (width * CHANNELS[color] * depth + 7) // 8):
        return None
    return width, height


class ScreenshotTests(unittest.TestCase):
    def test_three_to_five_pngs(self):
        files = sorted(SHOTS.iterdir())
        self.assertTrue(3 <= len(files) <= 5, [f.name for f in files])
        for path in files:
            self.assertEqual(path.suffix, ".png", path.name)
            self.assertFalse(path.is_symlink(), path.name)

    def test_each_is_a_png_at_least_1000_pixels_wide(self):
        for path in sorted(SHOTS.glob("*.png")):
            size = png_size(path.read_bytes())
            self.assertIsNotNone(size, f"{path.name} is not a PNG")
            width, height = size
            self.assertGreaterEqual(width, 1000, path.name)
            self.assertGreater(height, 0, path.name)

    def test_a_screenshot_cut_short_is_refused(self):
        data = sorted(SHOTS.glob("*.png"))[0].read_bytes()
        self.assertIsNotNone(png_size(data))
        for cut in (24, len(data) // 2, len(data) - 12, len(data) - 1):
            self.assertIsNone(png_size(data[:cut]), cut)
        damaged = bytearray(data)
        damaged[len(data) // 2] ^= 0xFF
        self.assertIsNone(png_size(bytes(damaged)))


if __name__ == "__main__":
    unittest.main()
