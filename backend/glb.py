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


@dataclass
class Animation:
    """One named animation."""

    name: str
    duration: float
    channels: list[Channel]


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
        """List the animations; one without a name is named after the file, as the checker does."""
        listed = self.doc.get("animations", [])
        animations = []
        for number, entry in enumerate(listed):
            name = entry.get("name")
            if not name:
                name = self.path.stem if len(listed) == 1 else f"{self.path.stem}_{number}"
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
            channels.append(Channel(node, target["path"], sampler["input"], sampler["output"]))
        return channels

    def last_time(self, accessor: int) -> float:
        """The time of the last key, which the file states without its data being read."""
        entry = self.doc["accessors"][accessor]
        if "max" in entry:
            return float(entry["max"][0])
        return float(self.read(accessor).max(initial=0.0))

    def read(self, accessor: int) -> np.ndarray:
        """Read one accessor from disk as numbers, one row per element."""
        entry = self.doc["accessors"][accessor]
        dtype = np.dtype(TYPES[entry["componentType"]])
        width = WIDTHS[entry["type"]]
        if "sparse" in entry or "bufferView" not in entry:
            raise ForgeError("The GLB stores animation keys in a form this app cannot read.")
        view = self.doc["bufferViews"][entry["bufferView"]]
        if view.get("byteStride", dtype.itemsize * width) != dtype.itemsize * width:
            raise ForgeError("The GLB stores animation keys in a form this app cannot read.")
        self._file.seek(self._binary_start + view.get("byteOffset", 0) + entry.get("byteOffset", 0))
        raw = self._file.read(entry["count"] * width * dtype.itemsize)
        rows = np.frombuffer(raw, dtype=dtype).reshape(entry["count"], width).astype(np.float64)
        if entry.get("normalized"):
            rows /= float(np.iinfo(dtype).max)
        return rows
