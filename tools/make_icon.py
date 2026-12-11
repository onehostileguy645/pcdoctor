"""Рисует значок приложения src/pcdoctor/assets/pcdoctor.ico без сторонних библиотек.

Синий скруглённый квадрат с белой линией пульса. Размеры 16–256 пикселей:
маленькие — в формате BMP (их понимают и Windows, и Tk), 256 — PNG.

    .venv\\Scripts\\python.exe tools\\make_icon.py
"""

from __future__ import annotations

import itertools
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "pcdoctor" / "assets" / "pcdoctor.ico"
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
TOP = (0x3B, 0x91, 0xF2)
BOTTOM = (0x1A, 0x66, 0xC9)
PULSE = [(0.17, 0.54), (0.36, 0.54), (0.45, 0.31), (0.56, 0.73), (0.65, 0.48), (0.83, 0.48)]


def _in_round_rect(x: float, y: float, r: float) -> bool:
    cx = min(max(x, r), 1 - r)
    cy = min(max(y, r), 1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _seg_dist(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def render(size: int) -> list[tuple[int, int, int, int]]:
    """Пиксели RGBA сверху вниз, со сглаживанием 4×4."""
    ss = 4
    margin = 0.06 if size >= 32 else 0.02
    radius = 0.23
    stroke = 0.085 if size >= 32 else 0.11
    pixels = []
    for y in range(size):
        for x in range(size):
            bg = line = 0
            for sy in range(ss):
                for sx in range(ss):
                    u = (x + (sx + 0.5) / ss) / size
                    v = (y + (sy + 0.5) / ss) / size
                    uu = (u - margin) / (1 - 2 * margin)
                    vv = (v - margin) / (1 - 2 * margin)
                    if 0 <= uu <= 1 and 0 <= vv <= 1 and _in_round_rect(uu, vv, radius):
                        bg += 1
                        d = min(_seg_dist(uu, vv, *a, *b) for a, b in itertools.pairwise(PULSE))
                        if d <= stroke / 2:
                            line += 1
            n = ss * ss
            if not bg:
                pixels.append((0, 0, 0, 0))
                continue
            t = y / max(1, size - 1)
            base = [round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3)]
            k = line / bg
            rgb = [round(c + (255 - c) * k) for c in base]
            pixels.append((*rgb, round(255 * bg / n)))
    return pixels


def bmp_entry(size: int, px: list) -> bytes:
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    rows = []
    for y in range(size - 1, -1, -1):  # BMP хранится снизу вверх
        row = px[y * size : (y + 1) * size]
        rows.append(b"".join(bytes((b, g, r, a)) for r, g, b, a in row))
    mask_row = ((size + 31) // 32) * 4
    return header + b"".join(rows) + b"\0" * mask_row * size


def png_entry(size: int, px: list) -> bytes:
    raw = b"".join(
        b"\0" + b"".join(bytes(p) for p in px[y * size : (y + 1) * size]) for y in range(size)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def build() -> bytes:
    images = []
    for size in SIZES:
        px = render(size)
        images.append((size, png_entry(size, px) if size >= 256 else bmp_entry(size, px)))
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in images:
        dim = 0 if size >= 256 else size
        out += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return out + b"".join(data for _, data in images)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(build())
    print(f"Готово: {OUT} ({OUT.stat().st_size // 1024} КБ)")
