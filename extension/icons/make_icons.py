"""Draw the toolbar icons: the app's own mark (``_MARK_ART`` in src/web/assets.py).

No third-party dependency: the repo venv has no Pillow or SVG renderer, and
four small PNGs aren't worth one. Geometry is rendered at 4x and
box-downsampled for antialiasing; PNG bytes are assembled by hand.

    .\\.venv\\Scripts\\python.exe extension\\icons\\make_icons.py

Re-run after the app's mark changes; the PNGs are checked in so a plain
"Load unpacked" needs no build step.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIZES = (16, 32, 48, 128)
SS = 4  # supersampling factor

BG = (0x0B, 0x0B, 0x0E)
RING = (0x13, 0x74, 0x83)
LINE = (0x22, 0xD3, 0xEE)

# The mark's 32-unit viewBox: a rounded tile, a 2-unit ring, and two speech
# bubbles drawn as strokes in a group at translate(6 6) scale(0.8333).
CORNER_RADIUS = 7 / 32
RING_WIDTH = 2 / 32
STROKE_WIDTH = 2.6 * 0.8333 / 32
BUBBLES = (
    ((4, 5), (14, 5), (14, 12), (8, 12), (5, 15), (5, 5)),
    ((20, 11), (20, 18), (17, 18), (17, 21), (14, 18), (10, 18)),
)
SEGMENTS = [
    tuple((6 + 0.8333 * v) / 32 for v in (*a, *b))
    for line in BUBBLES for a, b in zip(line, line[1:])
]


def _dist_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Shortest distance from a point to a line segment."""
    dx, dy = bx - ax, by - ay
    span = dx * dx + dy * dy
    t = 0.0 if span == 0 else ((px - ax) * dx + (py - ay) * dy) / span
    t = max(0.0, min(1.0, t))
    return ((px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2) ** 0.5


def _inside_rounded_square(x: float, y: float, r: float) -> bool:
    cx = min(max(x, r), 1.0 - r)
    cy = min(max(y, r), 1.0 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _sample(x: float, y: float) -> tuple[int, int, int, int]:
    """Colour of the unit-square point (x, y)."""
    if not _inside_rounded_square(x, y, CORNER_RADIUS):
        return (0, 0, 0, 0)

    if any(_dist_to_segment(x, y, *seg) <= STROKE_WIDTH / 2 for seg in SEGMENTS):
        return (*LINE, 255)
    inner = 1 - 2 * RING_WIDTH
    u, v = (x - RING_WIDTH) / inner, (y - RING_WIDTH) / inner
    in_ring = 0 <= u <= 1 and 0 <= v <= 1 and _inside_rounded_square(u, v, (5 / 32) / inner)
    return (*(BG if in_ring else RING), 255)


def _render(size: int) -> bytes:
    """RGBA rows for one icon, supersampled and box-filtered."""
    big = size * SS
    hi: list[tuple[int, int, int, int]] = []
    for py in range(big):
        for px in range(big):
            hi.append(_sample((px + 0.5) / big, (py + 0.5) / big))

    rows = bytearray()
    per_pixel = SS * SS
    for y in range(size):
        rows.append(0)  # PNG filter type: none
        for x in range(size):
            r = g = b = a = 0
            for sy in range(SS):
                base = (y * SS + sy) * big + x * SS
                for sx in range(SS):
                    pr, pg, pb, pa = hi[base + sx]
                    # Premultiply so transparent corners don't bleed dark edges.
                    r += pr * pa
                    g += pg * pa
                    b += pb * pa
                    a += pa
            if a:
                rows.extend((r // a, g // a, b // a, a // per_pixel))
            else:
                rows.extend((0, 0, 0, 0))
    return bytes(rows)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, size: int) -> None:
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8-bit RGBA
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(_render(size), 9))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def main() -> None:
    out = Path(__file__).resolve().parent
    for size in SIZES:
        target = out / f"icon-{size}.png"
        write_png(target, size)
        print(f"wrote {target.name} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
