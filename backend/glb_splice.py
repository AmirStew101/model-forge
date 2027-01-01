"""Put animations from one GLB into another without touching anything else in it."""
import copy
import json
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

import numpy as np

from backend.common import ForgeError
from backend.glb import BINARY_CHUNK, JSON_CHUNK, TYPES, WIDTHS, Glb, clip_name
from backend.pose_change import BoneChange, Span, with_keys

BONE_PATHS = ("translation", "rotation", "scale")
COPY_BLOCK = 4 * 1024 * 1024
# How many seconds apart two ends may be and still be the same.
SAME_TIME = 0.0005
FLOAT = 5126
# What a bone has where its node says nothing.
REST = {"rotation": [0.0, 0.0, 0.0, 1.0], "translation": [0.0, 0.0, 0.0]}

Track = tuple[str, str]
# The turn and the place of each bone, by its name.
Pose = dict[str, tuple[np.ndarray, np.ndarray]]


def find_clip(doc: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The animation that the app calls by this name, or None. One without a name in the file is left without."""
    entries = enumerate(doc.get("animations", []))
    return next((entry for number, entry in entries if clip_name(entry, number) == name), None)


class GlbFile:
    """An open GLB: its description, and where its binary part is in the file."""

    def __init__(self, path: Path) -> None:
        """Open the file and find its two parts."""
        self.path = path
        self.stream: BinaryIO = path.open("rb")
        self.binary_start = 0
        self.binary_size = 0
        self.doc: dict[str, Any] = {}
        try:
            self._find_parts()
        except (struct.error, ValueError) as error:
            self.stream.close()
            raise ForgeError(f"{path.name} is damaged or is not a GLB.") from error
        except ForgeError:
            self.stream.close()
            raise

    def __enter__(self) -> "GlbFile":
        """Start a `with` block."""
        return self

    def __exit__(self, *_error: object) -> None:
        """Close the file."""
        self.stream.close()

    def _find_parts(self) -> None:
        """Read the description and note where the binary part lies."""
        magic, _version, length = struct.unpack("<4sII", self.stream.read(12))
        if magic != b"glTF" or length > self.path.stat().st_size:
            raise ForgeError(f"{self.path.name} is damaged or is not a GLB.")
        offset = 12
        while offset < length:
            self.stream.seek(offset)
            size, kind = struct.unpack("<II", self.stream.read(8))
            if kind == JSON_CHUNK:
                self.doc = json.loads(self.stream.read(size))
            elif kind == BINARY_CHUNK:
                self.binary_start, self.binary_size = offset + 8, size
            offset += 8 + size
        buffers = self.doc.get("buffers", [])
        if len(buffers) != 1 or "uri" in buffers[0]:
            raise ForgeError(f"{self.path.name} keeps its data outside the file, which this app cannot join.")

    def animation(self, name: str) -> dict[str, Any] | None:
        """The animation of this name, or None."""
        return find_clip(self.doc, name)

    def node_name(self, index: int) -> str:
        """The name of a node, or its number when it has none."""
        return self.doc["nodes"][index].get("name", str(index))

    def track(self, channel: dict[str, Any]) -> Track:
        """The node name and property a channel moves."""
        return self.node_name(channel["target"]["node"]), channel["target"]["path"]

    def raw(self, accessor: int) -> bytes:
        """The bytes of one accessor."""
        entry = self.doc["accessors"][accessor]
        size = np.dtype(TYPES[entry["componentType"]]).itemsize * WIDTHS[entry["type"]]
        view = self.doc["bufferViews"][entry["bufferView"]] if "bufferView" in entry else None
        if view is None or "sparse" in entry or view.get("byteStride", size) != size:
            raise ForgeError(f"{self.path.name} stores animation keys in a form this app cannot copy.")
        self.stream.seek(self.binary_start + view.get("byteOffset", 0) + entry.get("byteOffset", 0))
        return self.stream.read(entry["count"] * size)


class Splicer:
    """Builds the new description and the key data to add behind the base file's own."""

    def __init__(self, base: GlbFile, donor: GlbFile) -> None:
        """Start from the base file as it is."""
        self.base = base
        self.donor = donor
        self.doc = copy.deepcopy(base.doc)
        self.added = bytearray()
        # The base file's data, without the padding at its end, so that what is added starts on a multiple of 4.
        self.start = -(-base.doc["buffers"][0]["byteLength"] // 4) * 4
        # The clips whose length changed: seconds before and after, and whether they have shape tracks.
        self.lengths: dict[str, tuple[float, float, bool]] = {}
        self._copied: dict[tuple[int, bool], int] = {}
        self._nodes = self._nodes_by_name()

    def _nodes_by_name(self) -> dict[str, int]:
        """The base file's nodes by name; of two with one name the bone counts."""
        joints = {joint for skin in self.doc.get("skins", []) for joint in skin["joints"]}
        found: dict[str, int] = {}
        for index in range(len(self.doc["nodes"])):
            name = self.base.node_name(index)
            if name not in found or index in joints:
                found[name] = index
        return found

    def replace(self, clip: str, wanted: set[Track] | None) -> None:
        """Take a clip's bone tracks from the donor: all of them, or only the wanted ones."""
        source = self.donor.animation(clip)
        if source is None:
            raise ForgeError(f"{self.donor.path.name} has no clip called {clip}.")
        taken = {}
        for channel in source["channels"]:
            track = self.donor.track(channel)
            if track[1] in BONE_PATHS and (wanted is None or track in wanted):
                taken[track] = channel
        lacking = sorted({name for name, _path in taken if name not in self._nodes})
        if lacking:
            raise ForgeError(f"The current file has no bone called {', '.join(lacking)}.")
        target = find_clip(self.doc, clip)
        if target is None:
            target = {"name": clip, "channels": [], "samplers": []}
            self.doc.setdefault("animations", []).append(target)
        before = self._bone_end(target)
        self._fill(target, source, taken, wanted)
        after = self._bone_end(target)
        if before > 0 and after > 0 and abs(after - before) > SAME_TIME:
            shapes = [channel for channel in target["channels"] if channel["target"]["path"] == "weights"]
            self._move_keys(target, shapes, lambda times: times / before * after)
            self.lengths[clip] = (before, after, bool(shapes))

    def _bone_end(self, animation: dict[str, Any]) -> float:
        """When the last bone key of an animation is, in seconds; 0 when it has none."""
        ends = [
            self.doc["accessors"][animation["samplers"][channel["sampler"]]["input"]]["max"][0]
            for channel in animation["channels"]
            if channel["target"]["path"] in BONE_PATHS
        ]
        return max(ends, default=0.0)

    def retime(self, clip: str, convert: Callable[[np.ndarray], np.ndarray], turns: list[float]) -> None:
        """Move the key times of all of a clip's tracks, bones and shapes alike.

        `turns` are the seconds at which the speed changes. A moving track without a key there gets one, in line with
        the keys around it. No other value is added or changed.
        """
        target = find_clip(self.doc, clip)
        if target is None:
            raise ForgeError(f"The current file has no clip called {clip}.")
        for channel in target["channels"]:
            self._key_turns(target, channel, turns)
        self._move_keys(target, target["channels"], convert)

    def pose(self, clip: str, changes: list[BoneChange], span: Span, fps: float) -> None:
        """Change some bones' tracks in a clip by the pose rule. A track that is missing is made from the rest pose."""
        target = find_clip(self.doc, clip)
        if target is None:
            raise ForgeError(f"The current file has no clip called {clip}.")
        tracks = {self.base.track(channel): channel for channel in target["channels"] if "node" in channel["target"]}
        for change in changes:
            for path in change.paths():
                channel = tracks.get((change.bone, path))
                if channel is None:
                    channel = {"sampler": -1, "target": {"node": self._nodes[change.bone], "path": path}}
                    target["channels"].append(channel)
                self._pose_track(target, channel, change, span, fps)
        self._drop_unused_samplers(target)

    def bring_clips(self) -> list[str]:
        """Replace all the clips by the donor's, whole; return the meshes whose shape tracks no longer fit."""
        self.doc["animations"] = []
        shapeless: set[str] = set()
        for source in self.donor.doc.get("animations", []):
            channels: list[dict[str, Any]] = []
            samplers: list[dict[str, Any]] = []
            for channel in source["channels"]:
                track = self.donor.track(channel)
                if track[1] == "weights" and not self._has_same_shapes(channel["target"]["node"], track[0]):
                    shapeless.add(track[0])
                elif track[0] not in self._nodes:
                    raise ForgeError(f"The new model has no bone called {track[0]}.")
                else:
                    self._add(channel, track, source, channels, samplers)
            if channels:
                self.doc["animations"].append({**source, "channels": channels, "samplers": samplers})
        if not self.doc["animations"]:
            del self.doc["animations"]
        return sorted(shapeless)

    def _has_same_shapes(self, donor_node: int, name: str) -> bool:
        """Whether the new model's mesh of this name has as many shape keys as the donor's."""
        def shapes(doc: dict[str, Any], node: int) -> int:
            """The number of shape keys on a node's mesh."""
            mesh = doc["nodes"][node].get("mesh")
            return 0 if mesh is None else len(doc["meshes"][mesh]["primitives"][0].get("targets", []))

        return name in self._nodes and shapes(self.donor.doc, donor_node) == shapes(self.doc, self._nodes[name])

    def _pose_track(
        self,
        animation: dict[str, Any],
        channel: dict[str, Any],
        change: BoneChange,
        span: Span,
        fps: float,
    ) -> None:
        """Give one track keys that follow the change; its keys outside the change keep their values."""
        path = channel["target"]["path"]
        if channel["sampler"] < 0:
            rest = self.doc["nodes"][channel["target"]["node"]].get(path, REST[path])
            times, values = np.array([0.0, span.last / fps]), np.array([rest, rest], dtype=np.float64)
        else:
            sampler = animation["samplers"][channel["sampler"]]
            if sampler.get("interpolation", "LINEAR") != "LINEAR":
                raise ForgeError(f"The keys of {change.bone} step or curve in this clip, which a pose cannot follow.")
            times = self._numbers(sampler["input"])[:, 0]
            values = self._numbers(sampler["output"])
        frames = with_keys(times * fps, span.key_frames())
        keyed = np.array([track_value(times * fps, values, frame, path == "rotation") for frame in frames])
        weights = span.weights(frames)
        posed = np.where(weights[:, None] > 0, change.apply(path, keyed, weights), keyed).astype(np.float32)
        kept = {round(float(time * fps), 6): time for time in times}
        seconds = np.array([kept.get(round(float(frame), 6), frame / fps) for frame in frames], dtype=np.float32)
        channel["sampler"] = len(animation["samplers"])
        kind = {"componentType": FLOAT, "count": len(frames)}
        animation["samplers"].append({
            "input": self._add_accessor(seconds.tobytes(), {**kind, "type": "SCALAR"}, True),
            "output": self._add_accessor(posed.tobytes(), {**kind, "type": "VEC4" if path == "rotation" else "VEC3"}, False),
            "interpolation": "LINEAR",
        })

    def _numbers(self, accessor: int) -> np.ndarray:
        """An accessor's values, one row for each element."""
        entry = self.doc["accessors"][accessor]
        dtype = np.dtype(TYPES[entry["componentType"]])
        rows = np.frombuffer(self._raw(accessor), dtype=dtype).reshape(entry["count"], WIDTHS[entry["type"]])
        return rows / float(np.iinfo(dtype).max) if entry.get("normalized") else rows.astype(np.float64)

    def _key_turns(self, animation: dict[str, Any], channel: dict[str, Any], turns: list[float]) -> None:
        """Give a track a key at every turn that falls between two of its keys."""
        sampler = animation["samplers"][channel["sampler"]]
        times_entry, values_entry = (self.doc["accessors"][sampler[key]] for key in ("input", "output"))
        if sampler.get("interpolation", "LINEAR") != "LINEAR" or values_entry["componentType"] != FLOAT:
            return
        times = np.frombuffer(self.base.raw(sampler["input"]), dtype=np.float32).astype(np.float64)
        lacking = [turn for turn in turns if times[0] < turn < times[-1] and np.abs(times - turn).min() > SAME_TIME]
        values = np.frombuffer(self.base.raw(sampler["output"]), dtype=np.float32).reshape(len(times), -1)
        if not lacking or (values == values[0]).all():
            return
        is_turn = channel["target"]["path"] == "rotation"
        rows = [sample_track(times, values.astype(np.float64), turn, is_turn) for turn in lacking]
        places = np.searchsorted(times, lacking)
        all_times = np.insert(times, places, lacking).astype(np.float32)
        all_values = np.insert(values, places, np.array(rows, dtype=np.float32), axis=0)
        channel["sampler"] = len(animation["samplers"])
        animation["samplers"].append({
            **sampler,
            "input": self._add_accessor(all_times.tobytes(), {**times_entry, "count": len(all_times)}, True),
            "output": self._add_accessor(
                all_values.tobytes(), {**values_entry, "count": all_values.size // WIDTHS[values_entry["type"]]}, False
            ),
        })

    def _move_keys(
        self,
        animation: dict[str, Any],
        channels: list[dict[str, Any]],
        convert: Callable[[np.ndarray], np.ndarray],
    ) -> None:
        """Give some of an animation's channels, whose keys are the base file's, new key times."""
        moved: dict[int, int] = {}
        for channel in channels:
            sampler = animation["samplers"][channel["sampler"]]
            number = sampler["input"]
            if number not in moved:
                entry = self.doc["accessors"][number]
                times = np.frombuffer(self._raw(number), dtype=TYPES[entry["componentType"]])
                moved[number] = self._add_accessor(convert(times.astype(np.float64)).astype(times.dtype).tobytes(), entry, True)
            channel["sampler"] = len(animation["samplers"])
            animation["samplers"].append({**sampler, "input": moved[number]})
        self._drop_unused_samplers(animation)

    def _raw(self, accessor: int) -> bytes:
        """The bytes of an accessor of the new file: the base file's own, or one that was added."""
        if accessor < len(self.base.doc["accessors"]):
            return self.base.raw(accessor)
        view = self.doc["bufferViews"][self.doc["accessors"][accessor]["bufferView"]]
        start = view["byteOffset"] - self.start
        return bytes(self.added[start:start + view["byteLength"]])

    def _drop_unused_samplers(self, animation: dict[str, Any]) -> None:
        """Remove the samplers no channel uses any more."""
        used = sorted({channel["sampler"] for channel in animation["channels"]})
        places = {number: place for place, number in enumerate(used)}
        for channel in animation["channels"]:
            channel["sampler"] = places[channel["sampler"]]
        animation["samplers"] = [animation["samplers"][number] for number in used]

    def _fill(
        self,
        target: dict[str, Any],
        source: dict[str, Any],
        taken: dict[Track, dict[str, Any]],
        wanted: set[Track] | None,
    ) -> None:
        """Rebuild a clip's channels: kept ones first in their order, replaced ones in place, new ones last."""
        channels: list[dict[str, Any]] = []
        samplers: list[dict[str, Any]] = []
        kept_samplers: dict[int, int] = {}
        for channel in target["channels"]:
            track = self.base.track(channel) if "node" in channel["target"] else ("", "")
            if track in taken:
                self._add(taken.pop(track), track, source, channels, samplers)
            elif track[1] not in BONE_PATHS or (wanted is not None and track not in wanted):
                number = channel["sampler"]
                if number not in kept_samplers:
                    kept_samplers[number] = len(samplers)
                    samplers.append(target["samplers"][number])
                channels.append({**channel, "sampler": kept_samplers[number]})
        for track, channel in taken.items():
            self._add(channel, track, source, channels, samplers)
        if not channels:
            raise ForgeError(f"The clip {target['name']} would be left with nothing in it.")
        target["channels"], target["samplers"] = channels, samplers

    def _add(
        self,
        channel: dict[str, Any],
        track: Track,
        source: dict[str, Any],
        channels: list[dict[str, Any]],
        samplers: list[dict[str, Any]],
    ) -> None:
        """Add one of the donor's channels, with its keys, to the clip being built."""
        sampler = source["samplers"][channel["sampler"]]
        times, values = self._copy_keys(sampler["input"], True), self._copy_keys(sampler["output"], False)
        channels.append({"sampler": len(samplers), "target": {"node": self._nodes[track[0]], "path": track[1]}})
        samplers.append({**sampler, "input": times, "output": values})

    def _copy_keys(self, accessor: int, is_time: bool) -> int:
        """Copy one of the donor's accessors behind the base file's data, once, and return its new number."""
        if (accessor, is_time) in self._copied:
            return self._copied[(accessor, is_time)]
        number = self._add_accessor(self.donor.raw(accessor), self.donor.doc["accessors"][accessor], is_time)
        self._copied[(accessor, is_time)] = number
        return number

    def _add_accessor(self, raw: bytes, like: dict[str, Any], is_time: bool) -> int:
        """Add key data behind the base file's own, described like another accessor, and return its number."""
        self.added.extend(b"\0" * (-len(self.added) % 4))
        view = {"buffer": 0, "byteOffset": self.start + len(self.added), "byteLength": len(raw)}
        self.added.extend(raw)
        entry = {key: value for key, value in like.items() if key != "byteOffset"}
        entry["bufferView"] = len(self.doc["bufferViews"])
        if is_time:
            times = np.frombuffer(raw, dtype=TYPES[entry["componentType"]])
            entry["min"], entry["max"] = [float(times.min())], [float(times.max())]
        self.doc["bufferViews"].append(view)
        self.doc["accessors"].append(entry)
        return len(self.doc["accessors"]) - 1

    def write(self, path: Path) -> None:
        """Write the new file: the new description, the base file's data as it was, and the added keys."""
        self.added.extend(b"\0" * (-len(self.added) % 4))
        size = self.start + len(self.added)
        self.doc["buffers"][0]["byteLength"] = size
        text = json.dumps(self.doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        text += b" " * (-len(text) % 4)
        with path.open("wb") as output:
            output.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + size))
            output.write(struct.pack("<II", len(text), JSON_CHUNK))
            output.write(text)
            output.write(struct.pack("<II", size, BINARY_CHUNK))
            self._write_base_data(output)
            output.write(self.added)

    def _write_base_data(self, output: BinaryIO) -> None:
        """Copy the base file's data block by block, padded to where the added keys start."""
        left = min(self.base.doc["buffers"][0]["byteLength"], self.base.binary_size)
        output_padding = self.start - left
        self.base.stream.seek(self.base.binary_start)
        while left:
            block = self.base.stream.read(min(left, COPY_BLOCK))
            if not block:
                raise ForgeError(f"{self.base.path.name} is not complete.")
            output.write(block)
            left -= len(block)
        output.write(b"\0" * output_padding)


def own_pose(glb: Path, clip: str, frame: float, fps: float) -> Pose:
    """The turn and the place of every bone in its parent at a frame of a clip."""
    with Glb(glb) as opened:
        nodes = opened.doc["nodes"]
        joints = {joint for skin in opened.doc.get("skins", []) for joint in skin["joints"]}
        rest = {nodes[joint].get("name", str(joint)): nodes[joint] for joint in sorted(joints)}
        found = {name: {path: np.array(node.get(path, REST[path]), dtype=float) for path in REST} for name, node in rest.items()}
        animation = next(animation for animation in opened.animations if animation.name == clip)
        for channel in animation.channels:
            if channel.node in found and channel.path in REST:
                frames = opened.read(channel.times).ravel() * fps
                found[channel.node][channel.path] = track_value(
                    frames, opened.read(channel.values), frame, channel.path == "rotation"
                )
    return {name: (paths["rotation"], paths["translation"]) for name, paths in found.items()}


def track_value(frames: np.ndarray, values: np.ndarray, frame: float, is_turn: bool) -> np.ndarray:
    """The value of a track at any frame: a key's own, one between two keys, or the nearest end's."""
    place = int(np.abs(frames - frame).argmin())
    if abs(frames[place] - frame) < 1e-6 or not frames[0] < frame < frames[-1]:
        return values[place]
    return sample_track(frames, values, frame, is_turn)


def sample_track(times: np.ndarray, values: np.ndarray, time: float, is_turn: bool) -> np.ndarray:
    """The value of a track between two keys, along the shortest arc for a rotation."""
    place = int(np.searchsorted(times, time))
    share = (time - times[place - 1]) / (times[place] - times[place - 1])
    before, after = values[place - 1], values[place]
    if not is_turn:
        return before + (after - before) * share
    if before @ after < 0:
        after = -after
    angle = np.arccos(min(before @ after, 1.0))
    if angle < 1e-6:
        return before
    mixed = (np.sin((1 - share) * angle) * before + np.sin(share * angle) * after) / np.sin(angle)
    return mixed / np.linalg.norm(mixed)


def splice(
    base_glb: Path,
    donor_glb: Path,
    clips: list[str],
    out_glb: Path,
    tracks: dict[str, set[Track]] | None = None,
) -> dict[str, tuple[float, float, bool]]:
    """Write the base file with the named clips' bone tracks taken from the donor, matched by node name.

    `tracks` limits a clip to some of its (node name, property) tracks: the base file keeps its others.
    Shape tracks always stay the base file's; when the bones' length changes, their key times are scaled to it. A clip
    the base file lacks is added. Returns the clips whose length changed: seconds before, after, and whether they have
    shape tracks.
    """
    with GlbFile(base_glb) as base, GlbFile(donor_glb) as donor:
        splicer = Splicer(base, donor)
        for clip in clips:
            splicer.replace(clip, None if tracks is None else tracks[clip])
        splicer.write(out_glb)
        return splicer.lengths


def retime_clip(
    base_glb: Path,
    clip: str,
    convert: Callable[[np.ndarray], np.ndarray],
    turns: list[float],
    out_glb: Path,
) -> None:
    """Write the base file with one clip's key times moved by `convert`, which takes and gives seconds.

    `turns` are the seconds, before the move, at which the speed changes.
    """
    with GlbFile(base_glb) as base:
        splicer = Splicer(base, base)
        splicer.retime(clip, convert, turns)
        splicer.write(out_glb)


def pose_clip(base_glb: Path, clip: str, changes: list[BoneChange], span: Span, fps: float, out_glb: Path) -> None:
    """Write the base file with some bones of one clip changed by the pose rule."""
    with GlbFile(base_glb) as base:
        splicer = Splicer(base, base)
        splicer.pose(clip, changes, span, fps)
        splicer.write(out_glb)


def bring_clips(base_glb: Path, donor_glb: Path, out_glb: Path) -> list[str]:
    """Write the base file with all of the donor's clips in place of its own, matched by node name.

    Returns the meshes whose shape tracks were left out because they no longer have the same number of shape keys.
    """
    with GlbFile(base_glb) as base, GlbFile(donor_glb) as donor:
        splicer = Splicer(base, donor)
        shapeless = splicer.bring_clips()
        splicer.write(out_glb)
        return shapeless
