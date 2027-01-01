"""One character file with its events and config, and the sampled pose of each of its clips."""
import json
from pathlib import Path

import numpy as np

import anatomy
import collide
import glbread


class Character:
    """A GLB, the events.json that describes its clips, and the per-character config."""

    def __init__(self, glb_path, config, events_path=None):
        """Load the files; events.json beside the GLB is used when none is named."""
        self.path, self.config = Path(glb_path), config
        self.glb = glbread.Glb(glb_path)
        if events_path and not Path(events_path).is_file():
            raise FileNotFoundError("no events file at %s" % events_path)
        events_path = Path(events_path) if events_path else self.path.with_name("events.json")
        self.events_path = events_path if events_path.is_file() else None
        self.events = json.loads(events_path.read_text(encoding="utf-8-sig")) if self.events_path else {}
        self.clips = self.events.get("clips", {})
        self.fps = self.events.get("fps", config["fps"])
        self.skeleton = anatomy.Skeleton(self.glb)
        self.arms = [anatomy.Arm(self.skeleton, bones) for bones in config["arms"]]
        self.meshes = self.glb.skinned()
        self.surface = self._surface(None)
        self.soles = {leg["toe"]: self._surface(leg["sole"]) for leg in config["legs"]}
        self._body = None
        self.gun_points = {}
        face = config["jaw"]["face_bones"]
        self.body_bones = np.array([i for i, name in enumerate(self.glb.names) if name not in face])
        skins = self.glb.doc.get("skins", [])
        self.joints = sorted({joint for skin in skins for joint in skin["joints"]}) or list(range(len(self.glb.names)))

    def _surface(self, bones):
        """The skinned vertices of the whole character, or of those mainly on the named bones."""
        if not self.meshes:
            raise ValueError("%s has no skinned mesh" % self.path)
        joints, weights, offsets = (np.concatenate([mesh[key] for mesh in self.meshes])
                                    for key in ("joints", "weights", "offsets"))
        if bones is not None:
            main = joints[np.arange(len(joints)), weights.argmax(axis=1)]
            mine = np.isin(main, [self.glb.index[name] for name in bones])
            joints, weights, offsets = joints[mine], weights[mine], offsets[mine]
        return glbread.Surface(joints, weights, offsets, self.skeleton.rest)

    def body(self):
        """The solid rest pose used to find limbs inside the body, built on first use."""
        if self._body is None:
            self._body = collide.Body(self, self.meshes)
        return self._body

    def info(self, name):
        """The events.json entry of a clip, empty when the file does not describe it."""
        return self.clips.get(name, {})

    def kind(self, name):
        """face, legs, upper_body or full_body; None when the events file does not say."""
        if name.startswith(self.config["face_prefix"]):
            return "face"
        return self.info(name).get("kind")

    def bone_index(self, name):
        """Node index of a bone."""
        return self.glb.index[name]

    def length(self, name):
        """Last key time of a clip in frames."""
        return max(times[-1] for times, _, _ in self.glb.animations[name].values()) * self.fps

    def tracks(self, name):
        """A clip's tracks with its companion layer filled in for the bones it does not key."""
        merged = dict(self.glb.animations[name])
        companion = self.info(name).get("companion")
        if companion in self.glb.animations:
            for key, track in self.glb.animations[companion].items():
                merged.setdefault(key, track)
        return merged

    def pose(self, name, frames):
        """Local rotations, local translations and world matrices of a composite clip at given frames."""
        t, r, s = self.glb.local_pose(self.tracks(name), np.asarray(frames, float) / self.fps)
        return r, t, self.glb.world_matrices(t, r, s)

    def sample(self, name):
        """The clip sampled at its keys, between its keys and on an even fine grid."""
        return Clip(self, name)


class Clip:
    """Every sampled frame of one clip, ready for the checks."""

    def __init__(self, character, name):
        """Sample keys, midpoints and the grid from the config's sample rate."""
        self.name, self.character = name, character
        self.info, self.kind = character.info(name), character.kind(name)
        own = character.glb.animations[name]
        keys = np.unique(np.concatenate([times for times, _, _ in own.values()])) * character.fps
        step = character.fps / character.config["sample_hz"]
        grid = np.arange(0, keys[-1] + step / 2, step)
        middle = (keys[1:] + keys[:-1]) / 2
        frames = np.unique(np.round(np.concatenate([keys, middle, grid]), 4))
        self.frames = frames[frames <= keys[-1] + 1e-3]
        self.end = float(self.frames[-1])
        self.r, self.t, self.world = character.pose(name, self.frames)
        self.keyed = {character.glb.names[node] for node, _ in own}
        self.faults, self.numbers, self.notes, self.remarks = [], {}, [], []

    def point(self, bone):
        """World position of a bone at every sample."""
        return self.world[:, self.character.bone_index(bone), :3, 3]

    def axis(self, bone):
        """World direction of a bone's long axis at every sample."""
        column = self.world[:, self.character.bone_index(bone), :3, 1]
        return anatomy.unit(column)

    def every(self, frames_apart):
        """Indices of samples roughly a given number of frames apart, always with the last one."""
        wanted = np.arange(0, self.end + 1e-6, frames_apart)
        picked = np.minimum(np.searchsorted(self.frames, wanted - 1e-4), len(self.frames) - 1)
        return np.unique(np.append(picked, len(self.frames) - 1))

    def fault(self, check, severity, text, frame=None, value=None, limit=None, span=None, parts=None, trace=None, **more):
        """Record a fault; severity orders the faults of one clip, 1 being just over the limit.

        span is the first and last offending frame, which an allow entry has to cover. parts are the bones at fault, the
        worst first, and trace is (frames, values), the measured value over the clip, of which one a frame is kept.
        """
        if span is None and frame is not None:
            span = (frame, frame)
        self.faults.append({"check": check, "severity": round(float(severity), 3), "text": text,
                            "frame": None if frame is None else round(float(frame), 3),
                            "span": None if span is None else [round(float(span[0]), 3), round(float(span[1]), 3)],
                            "value": None if value is None else round(float(value), 4), "limit": limit, **more})
        if parts:
            self.faults[-1]["parts"] = list(dict.fromkeys(parts))
        if trace is not None:
            self.faults[-1]["series"] = thinned(*trace, frame)

    def apply_allow_list(self):
        """Mark the faults someone has accepted, using the config's allow entries."""
        for entry in self.character.config.get("allow", []):
            if entry["clip"] != self.name:
                continue
            for fault in self.faults:
                if allows(entry, fault):
                    fault["allowed"] = entry["reason"]

    def open_faults(self):
        """The faults nobody has accepted."""
        return [fault for fault in self.faults if "allowed" not in fault]


def thinned(frames, values, worst):
    """A measured value at every whole frame, at the worst one, at its largest and at the last, as lists for the report."""
    wanted = np.append(np.arange(0, frames[-1]), [frames[-1], frames[np.abs(values).argmax()], frames[-1] if worst is None else worst])
    picked = np.unique(np.minimum(np.searchsorted(frames, wanted - 1e-3), len(frames) - 1))
    return {"frames": [round(float(frame), 3) for frame in frames[picked]],
            "values": [round(float(value), 4) for value in values[picked]]}


def allows(entry, fault):
    """Whether one allow entry covers a fault: same check, all its frames, and the named thing if any."""
    if entry["check"] != fault["check"] or entry.get("what", "") not in fault["text"]:
        return False
    if fault["span"] is not None:
        first, last = entry["frames"]
        if fault["span"][0] < first - 1e-3 or fault["span"][1] > last + 1e-3:
            return False
    return "up_to" not in entry or (fault["value"] is not None and abs(fault["value"]) <= entry["up_to"])


def runs(mask):
    """First and last index of every unbroken stretch of True."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
    return [(int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2])]
