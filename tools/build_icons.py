#!/usr/bin/env python3
"""Generate and verify derived brand icon assets using Python's standard library.

Canonical raster source: assets/rapadura-icon-1024.png (1024x1024 RGB PNG).
Canonical vector source matches https://rapadura.net/_landing/favicon.svg.
"""

from __future__ import annotations

import argparse
import binascii
import struct
import sys
import zlib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SOURCE_1024 = ASSETS / "rapadura-icon-1024.png"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

OFFICIAL_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">'
    '<rect width="64" height="64" rx="15" fill="#e8884a"/>'
    '<path d="M25 23h14l5 18H20z" fill="#2b1a10" stroke="#2b1a10" stroke-width="6" stroke-linejoin="round"/>'
    "</svg>\n"
).encode("utf-8")


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    crc = binascii.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def encode_png(width: int, height: int, color_type: int, rows: list[bytes]) -> bytes:
    """Encode an 8-bit PNG (RGB color_type=2 or RGBA color_type=6) deterministically."""
    channels = {2: 3, 6: 4}[color_type]
    if len(rows) != height or any(len(row) != width * channels for row in rows):
        raise ValueError(f"invalid row buffers for {width}x{height} color_type={color_type}")
    raw = b"".join(b"\x00" + row for row in rows)
    compressed = zlib.compress(raw, level=9)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return PNG_SIGNATURE + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", compressed) + _png_chunk(b"IEND", b"")


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_rgb_png(data: bytes) -> tuple[int, int, list[bytes]]:
    """Decode an 8-bit non-interlaced RGB PNG into per-row RGB bytes."""
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("not a PNG")
    pos = len(PNG_SIGNATURE)
    ihdr = None
    idat = bytearray()
    saw_end = False
    while pos + 12 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        end = pos + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG chunk")
        payload = data[pos + 8 : end - 4]
        (checksum,) = struct.unpack(">I", data[end - 4 : end])
        if (binascii.crc32(kind + payload) & 0xFFFFFFFF) != checksum:
            raise ValueError(f"bad PNG CRC in {kind!r}")
        if kind == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", payload)
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            saw_end = True
            break
        pos = end
    if not saw_end or ihdr is None:
        raise ValueError("incomplete PNG")
    width, height, bit_depth, color_type, comp, filt, interlace = ihdr
    if (bit_depth, color_type, comp, filt, interlace) != (8, 2, 0, 0, 0):
        raise ValueError(f"expected 8-bit RGB non-interlaced PNG, got {ihdr}")
    raw = zlib.decompress(bytes(idat))
    stride = width * 3
    if len(raw) != height * (stride + 1):
        raise ValueError("unexpected decompressed PNG size")

    rows: list[bytes] = []
    zeroes = bytes(stride)
    prev = zeroes
    for y in range(height):
        offset = y * (stride + 1)
        ftype = raw[offset]
        scan = raw[offset + 1 : offset + 1 + stride]
        if ftype == 0:
            prev = scan
            rows.append(prev)
            continue
        if ftype == 2:
            # PNG Up stores byte differences from the previous row. Flat
            # areas of the icon encode as hundreds of identical rows.
            if scan != zeroes:
                prev = bytes((a + b) & 0xFF for a, b in zip(scan, prev))
            rows.append(prev)
            continue
        recon = bytearray(stride)
        for i in range(stride):
            a = recon[i - 3] if i >= 3 else 0
            b = prev[i]
            c = prev[i - 3] if i >= 3 else 0
            val = scan[i]
            if ftype == 1:
                recon[i] = (val + a) & 0xFF
            elif ftype == 3:
                recon[i] = (val + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                recon[i] = (val + _paeth(a, b, c)) & 0xFF
            else:
                raise ValueError(f"unsupported PNG filter type {ftype}")
        prev = bytes(recon)
        rows.append(prev)
    return width, height, rows


def downsample_rgb(width: int, height: int, rows: list[bytes], target: int) -> bytes:
    """Deterministically area-average downsample a square RGB PNG to target x target."""
    if width != height or target <= 0:
        raise ValueError("source must be square and target > 0")
    # The image is square. Compute pixel coverage once for both axes,
    # preserving the original order of the weighted sums and rounding.
    scale = width / target
    spans = []
    for i in range(target):
        start, end = i * scale, (i + 1) * scale
        pixels = range(int(start), min(width, int(end - 1e-9) + 1))
        spans.append([(j, min(end, j + 1.0) - max(start, float(j))) for j in pixels])

    # A run of identical source rows also repeats the output row when
    # vertical coverage is the same. Keep only the last few combinations.
    @lru_cache(maxsize=8)
    def resize_row(samples: tuple[tuple[bytes, float], ...]) -> bytes:
        row_buf = bytearray(target * 3)
        for tx, span in enumerate(spans):
            r_acc = g_acc = b_acc = w_acc = 0.0
            for src_row, wy in samples:
                for sx, wx in span:
                    w = wx * wy
                    idx = sx * 3
                    r_acc += src_row[idx] * w
                    g_acc += src_row[idx + 1] * w
                    b_acc += src_row[idx + 2] * w
                    w_acc += w
            dst = tx * 3
            row_buf[dst] = min(255, int(round(r_acc / w_acc)))
            row_buf[dst + 1] = min(255, int(round(g_acc / w_acc)))
            row_buf[dst + 2] = min(255, int(round(b_acc / w_acc)))
        return bytes(row_buf)

    out_rows = [resize_row(tuple((rows[y], wy) for y, wy in span)) for span in spans]
    return encode_png(target, target, 2, out_rows)


def _point_in_trapezoid(x: float, y: float) -> bool:
    """Test whether (x, y) in 64x64 favicon coordinates lies inside rounded trapezoid M25 23h14l5 18H20z (stroke-width 6)."""
    # Core trapezoid: top y=23, x in [25, 39]; bottom y=41, x in [20, 44].
    # Stroke width 6 with round join expands outward by radius 3.0 cleanly via rounded box/segment distance.
    vertices = ((25.0, 23.0), (39.0, 23.0), (44.0, 41.0), (20.0, 41.0))
    if 23.0 <= y <= 41.0:
        t = (y - 23.0) / 18.0
        left = 25.0 + (20.0 - 25.0) * t
        right = 39.0 + (44.0 - 39.0) * t
        if left <= x <= right:
            return True
    radius_sq = 3.0 * 3.0
    for i in range(4):
        x1, y1 = vertices[i]
        x2, y2 = vertices[(i + 1) % 4]
        dx, dy = x2 - x1, y2 - y1
        seg_len_sq = dx * dx + dy * dy
        proj = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / seg_len_sq))
        px, py = x1 + proj * dx, y1 + proj * dy
        if (x - px) ** 2 + (y - py) ** 2 <= radius_sq:
            return True
    return False


def build_outline_32_png() -> bytes:
    """Build 32x32 white transparent outline PNG for Microsoft Teams / M365 Copilot."""
    size = 32
    samples = 4
    inv = 1.0 / (samples * samples)
    rows: list[bytes] = []
    for py in range(size):
        row = bytearray(size * 4)
        for px in range(size):
            hits = 0
            for sy in range(samples):
                fy = (py + (sy + 0.5) / samples) * (64.0 / size)
                for sx in range(samples):
                    fx = (px + (sx + 0.5) / samples) * (64.0 / size)
                    if _point_in_trapezoid(fx, fy):
                        hits += 1
            alpha = min(255, int(round(255.0 * hits * inv)))
            idx = px * 4
            if alpha > 0:
                row[idx] = 255
                row[idx + 1] = 255
                row[idx + 2] = 255
                row[idx + 3] = alpha
        rows.append(bytes(row))
    return encode_png(size, size, 6, rows)


def desired_icons(source_path: Path = SOURCE_1024) -> dict[Path, bytes]:
    width, height, rows = decode_rgb_png(source_path.read_bytes())
    if (width, height) != (1024, 1024):
        raise ValueError(f"expected 1024x1024 source icon, got {width}x{height}")
    assets_dir = source_path.parent
    return {
        assets_dir / "rapadura-icon-512.png": downsample_rgb(width, height, rows, 512),
        assets_dir / "rapadura-icon-192.png": downsample_rgb(width, height, rows, 192),
        assets_dir / "rapadura-icon-outline-32.png": build_outline_32_png(),
        assets_dir / "rapadura-icon.svg": OFFICIAL_FAVICON_SVG,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify generated icons match disk byte-for-byte")
    args = parser.parse_args(argv)

    outputs = desired_icons()
    stale: list[Path] = []
    for path, content in sorted(outputs.items()):
        if args.check:
            if not path.is_file() or path.read_bytes() != content:
                stale.append(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            print(f"wrote {path.relative_to(ROOT)} ({len(content)} bytes)")

    if args.check:
        if stale:
            for path in stale:
                print(f"icon drift: {path.relative_to(ROOT)} differs from generator; run python3 tools/build_icons.py", file=sys.stderr)
            return 1
        print(f"icons ok ({len(outputs)} generated assets match)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
