"""Read the animations of a GLB file without loading its meshes and textures."""
import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

import numpy as np

from backend.common import ForgeError

WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
JSON_CHUNK, BINARY_CHUNK = 0x4E4F534A, 0x004E4942


@dataclass
class Channel:
    """One animated property of one node, by the numbers of its key times and values in the file."""

    node: str
    path: str
    times: int
    values: int
    interpolation: str = "LINEAR"


@dataclass
class Animation:
    """One named animation."""

    name: str
    duration: float
    channels: list[Channel]


def clip_name(entry: dict[str, Any], number: int) -> str:
    """What an animation is called: its name, or by its place in the file when it has none, as the page's loader does."""
    return entry.get("name") or f"animation_{number}"


def own_axes(node: dict[str, Any]) -> np.ndarray:
    """A node's turn and scale at rest, as a 3 by 3 matrix."""
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T[:3, :3]
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    turn = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    return turn * np.array(node.get("scale", [1, 1, 1]), dtype=np.float64)


class Glb:
    """An open GLB file. Use it in a `with` block; key data is read from disk only when asked for."""

    def __init__(self, path: Path) -> None:
        """Open the file and read its description."""
        self.path = path
        self._file: BinaryIO = path.open("rb")
        try:
            self.doc, self._binary_start = self._read_chunks()
            self.animations = self._read_animations()
        except ForgeError:
            self._file.close()
            raise
        except (ValueError, KeyError, IndexError, TypeError, struct.error) as error:
            self._file.close()
            raise ForgeError("The GLB is damaged, or it is not a GLB file.") from error

    def __enter__(self) -> "Glb":
        """Start a `with` block."""
        return self

    def __exit__(self, *_error: object) -> None:
        """Close the file."""
        self._file.close()

    def _read_chunks(self) -> tuple[dict[str, Any], int]:
        """Return the description and where the binary data starts, checking that the file is whole."""
        magic, _version, length = struct.unpack("<4sII", self._file.read(12))
        if magic != b"glTF":
            raise ForgeError("The file is not a GLB file.")
        if length > self.path.stat().st_size:
            raise ForgeError("The GLB is not complete. It may still be being written.")
        doc: dict[str, Any] = {}
        binary_start = 0
        offset = 12
        while offset < length:
            self._file.seek(offset)
            size, kind = struct.unpack("<II", self._file.read(8))
            if kind == JSON_CHUNK:
                doc = json.loads(self._file.read(size))
            elif kind == BINARY_CHUNK:
                binary_start = offset + 8
            offset += 8 + size
        return doc, binary_start

    def _read_animations(self) -> list[Animation]:
        """List the animations."""
        animations = []
        for number, entry in enumerate(self.doc.get("animations", [])):
            name = clip_name(entry, number)
            channels = self._read_channels(entry)
            duration = max((self.last_time(channel.times) for channel in channels), default=0.0)
            animations.append(Animation(name, duration, channels))
        return animations

    def _read_channels(self, entry: dict[str, Any]) -> list[Channel]:
        """List what one animation moves, leaving out channels that name no node."""
        channels = []
        for channel in entry["channels"]:
            target = channel["target"]
            if "node" not in target:
                continue
            node = self.doc["nodes"][target["node"]].get("name", str(target["node"]))
            sampler = entry["samplers"][channel["sampler"]]
            interpolation = sampler.get("interpolation", "LINEAR")
            channels.append(Channel(node, target["path"], sampler["input"], sampler["output"], interpolation))
        return channels

    def parent_axes(self, name: str) -> np.ndarray:
        """The 3 by 3 matrix that takes a move of a node, in its parent's units, to metres in the world, at rest."""
        nodes = self.doc["nodes"]
        above = {child: number for number, node in enumerate(nodes) for child in node.get("children", [])}
        number = above.get(next(number for number, node in enumerate(nodes) if node.get("name") == name))
        axes = np.eye(3)
        while number is not None:
            axes = own_axes(nodes[number]) @ axes
            number = above.get(number)
        return axes

    def last_time(self, accessor: int) -> float:
        """The time of the last key, which the file states without its data being read."""
        entry = self.doc["accessors"][accessor]
        if "max" in entry:
            return float(entry["max"][0])
        return float(self.read(accessor).max(initial=0.0))

    def ends(self, channel: Channel) -> tuple[np.ndarray, np.ndarray]:
        """The values of a channel's first and last keys, read without the keys between."""
        keys = self.doc["accessors"][channel.times]["count"]
        # A cubic curve stores three elements a key: the slope in, the value and the slope out.
        parts = 3 if channel.interpolation == "CUBICSPLINE" else 1
        # One element is one value, except for shape weights, where a value takes one element a shape.
        size = self.doc["accessors"][channel.values]["count"] // (keys * parts)
        first = size if parts == 3 else 0
        last = first + (keys - 1) * parts * size
        return self.read(channel.values, first, size), self.read(channel.values, last, size)

    def read(self, accessor: int, first: int = 0, count: int | None = None) -> np.ndarray:
        """Read an accessor from disk as numbers, one row per element: all of it, or `count` rows from `first`."""
        entry = self.doc["accessors"][accessor]
        dtype = np.dtype(TYPES[entry["componentType"]])
        width = WIDTHS[entry["type"]]
        if "sparse" in entry or "bufferView" not in entry:
            raise ForgeError("The GLB stores its data in a form this app cannot read.")
        view = self.doc["bufferViews"][entry["bufferView"]]
        size = dtype.itemsize * width
        # How far apart the elements start: farther than their size when other data lies between them.
        stride = view.get("byteStride") or size
        if count is None:
            count = entry["count"] - first
        if count == 0:
            return np.empty((0, width))
        start = self._binary_start + view.get("byteOffset", 0) + entry.get("byteOffset", 0)
        self._file.seek(start + first * stride)
        raw = self._file.read((count - 1) * stride + size)
        rows = np.ndarray((count, width), dtype, raw, strides=(stride, dtype.itemsize)).astype(np.float64)
        if entry.get("normalized"):
            rows /= float(np.iinfo(dtype).max)
        return rows
