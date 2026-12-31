"""Draw the app's icon with the standard library only: python launcher/make_icon.py

Writes icon.ico (16, 32, 48 and 256 pixels) and icon_256.png beside this file. The mark is an anvil seen from the side
with a keyframe diamond above it. Small sizes have their own, simpler drawing on whole pixels, so that they stay sharp.
"""
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
TILE = (0x1F, 0x22, 0x26)
EDGE = (0x36, 0x3B, 0x42)
STEEL = (0xE4, 0xE7, 0xEB)
ACCENT = (0x4F, 0xB3, 0xA5)
SAMPLES = 8

Point = tuple[float, float]
Color = tuple[int, int, int]

# Each drawing: its grid, the tile's corner radius and edge width, the anvil and the diamond, in the grid's units.
LARGE = {
    "grid": 64, "corner": 13, "edge": 1.25,
    "anvil": [
        (5, 31), (17, 31), (17, 28), (57, 28), (57, 36), (45, 39), (40, 43), (40, 47), (50, 52), (50, 57),
        (16, 57), (16, 52), (26, 47), (26, 43), (22, 40), (14, 38), (8, 35),
    ],
    "diamond": [(37, 6), (46, 15), (37, 24), (28, 15)],
}
SMALL = {
    "grid": 16, "corner": 3, "edge": 0,
    "anvil": [
        (1, 7), (15, 7), (15, 9), (11, 10), (10, 11), (10, 12), (13, 13), (13, 15), (3, 15), (3, 13), (6, 12), (6, 11),
        (5, 10), (3, 9),
    ],
    "diamond": [(8, 0.5), (10.75, 3.25), (8, 6), (5.25, 3.25)],
}
TINY = {**SMALL, "diamond": [(8, 0), (11, 3), (8, 6), (5, 3)]}


def is_inside(shape: list[Point], x: float, y: float) -> bool:
    """Whether a point lies in a polygon."""
    inside = False
    for (x1, y1), (x2, y2) in zip(shape, shape[1:] + shape[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def is_in_tile(size: float, corner: float, inset: float, x: float, y: float) -> bool:
    """Whether a point lies in the rounded square, drawn in from its edge by `inset`."""
    low, high, radius = inset, size - inset, corner - inset
    if not (low <= x <= high and low <= y <= high):
        return False
    dx = max(low + radius - x, x - (high - radius), 0)
    dy = max(low + radius - y, y - (high - radius), 0)
    return dx * dx + dy * dy <= radius * radius


def color_at(drawing: dict, x: float, y: float) -> Color | None:
    """The color at a point of the drawing, or None outside the tile."""
    if not is_in_tile(drawing["grid"], drawing["corner"], 0, x, y):
        return None
    if is_inside(drawing["diamond"], x, y):
        return ACCENT
    if is_inside(drawing["anvil"], x, y):
        return STEEL
    return TILE if is_in_tile(drawing["grid"], drawing["corner"], drawing["edge"], x, y) else EDGE


def draw(size: int) -> list[bytes]:
    """Draw the icon at one size and return its rows of red, green, blue and alpha."""
    drawing = TINY if size <= 16 else SMALL if size <= 32 else LARGE
    scale = drawing["grid"] / size
    rows = []
    for row in range(size):
        pixels = bytearray()
        for column in range(size):
            found = [
                color_at(drawing, (column + (i + 0.5) / SAMPLES) * scale, (row + (j + 0.5) / SAMPLES) * scale)
                for j in range(SAMPLES) for i in range(SAMPLES)
            ]
            shown = [color for color in found if color is not None]
            mixed = [round(sum(color[part] for color in shown) / len(shown)) for part in range(3)] if shown else [0, 0, 0]
            pixels += bytes([*mixed, round(255 * len(shown) / len(found))])
        rows.append(bytes(pixels))
    return rows


def as_png(rows: list[bytes]) -> bytes:
    """Pack rows of pixels as a PNG."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        """One part of the file, with its length and checksum."""
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", len(rows[0]) // 4, len(rows), 8, 6, 0, 0, 0)
    data = zlib.compress(b"".join(b"\0" + row for row in rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


def as_bitmap(rows: list[bytes]) -> bytes:
    """Pack rows of pixels as the bitmap an .ico holds: from the bottom up, blue first, then an empty mask."""
    size = len(rows)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = bytearray()
    for row in reversed(rows):
        for start in range(0, len(row), 4):
            red, green, blue, alpha = row[start:start + 4]
            pixels += bytes([blue, green, red, alpha])
    return header + bytes(pixels) + b"\0" * (((size + 31) // 32) * 4 * size)


def as_icon(images: dict[int, bytes]) -> bytes:
    """Pack images of several sizes as an .ico."""
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for size, image in images.items():
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset + len(data))
        data += image
    return struct.pack("<HHH", 0, 1, len(images)) + entries + data


def main() -> None:
    """Draw every size and write the files."""
    drawn = {size: draw(size) for size in (16, 32, 48, 256)}
    images = {size: as_png(rows) if size == 256 else as_bitmap(rows) for size, rows in drawn.items()}
    (HERE / "icon.ico").write_bytes(as_icon(images))
    (HERE / "icon_256.png").write_bytes(images[256])
    print("Wrote icon.ico and icon_256.png")


if __name__ == "__main__":
    main()
