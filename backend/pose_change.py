"""The rule a pose made by hand follows. The page previews with the same one, in web/js/pose_rule.js.

`q'(t) = q(t) * slerp(identity, d, w(t))` and `p'(t) = p(t) + w(t) * m`, with `w` 1 inside the span, falling to 0 over
`blend` frames outside each edge as `s*s*(3 - 2*s)`.
"""
import math
from typing import Any

import numpy as np

from backend.common import ForgeError

LONGEST_BLEND = 1000
# In the world, in metres.
FARTHEST_MOVE = 100.0
# With no blend the change starts and ends within this many frames of the span.
SUDDEN = 0.01
SAME_FRAME = 0.005
NO_TURN = 1e-7
NAMED_AXES = ("bent", "twisted", "turned sideways")


def slerp_rows(first: np.ndarray, second: np.ndarray, share: np.ndarray) -> np.ndarray:
    """Turn between quaternions row by row, the short way round."""
    cosine = np.sum(first * second, axis=1)
    second = np.where(cosine[:, None] < 0, -second, second)
    angle = np.arccos(np.minimum(np.abs(cosine), 1.0))
    sine = np.sin(angle)
    is_small = sine < 1e-6
    safe = np.where(is_small, 1.0, sine)
    one = np.where(is_small, 1 - share, np.sin((1 - share) * angle) / safe)
    two = np.where(is_small, share, np.sin(share * angle) / safe)
    mixed = one[:, None] * first + two[:, None] * second
    return mixed / np.linalg.norm(mixed, axis=1)[:, None]


def multiply(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """Multiply quaternions row by row, in x, y, z, w order."""
    (ax, ay, az, aw), (bx, by, bz, bw) = first.T, second.T
    return np.stack([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ], axis=1)


class Span:
    """The frames a change covers, and how it fades in and out."""

    def __init__(self, span: Any, last: float) -> None:
        """Check what the page sent against the clip's last frame."""
        if not isinstance(span, dict) or span.get("mode") not in ("frame", "range", "clip"):
            raise ForgeError("A pose applies to a frame, a range or the whole clip.")
        self.mode: str = span["mode"]
        self.last = last
        self.start, self.end, self.blend = 0.0, last, 0
        if self.mode == "clip":
            return
        names = ("frame", "frame") if self.mode == "frame" else ("start", "end")
        self.start, self.end = (self._whole(span.get(name), "The pose's frames") for name in names)
        self.blend = self._whole(span.get("blend"), "The blend")
        if not 0 <= self.start <= self.end <= math.ceil(last):
            raise ForgeError(f"The pose's frames must go forward and lie between 0 and {last:g}.")
        if not 0 <= self.blend <= LONGEST_BLEND:
            raise ForgeError(f"The blend must be from 0 to {LONGEST_BLEND} frames.")

    def _whole(self, value: Any, what: str) -> int:
        """A whole frame number, or a refusal."""
        if type(value) is not int:
            raise ForgeError(f"{what} must be whole numbers.")
        return value

    def weights(self, frames: np.ndarray) -> np.ndarray:
        """How much of the change there is at each frame, from 0 to 1."""
        if self.mode == "clip":
            return np.ones(len(frames))
        outside = np.maximum(np.maximum(self.start - frames, frames - self.end), 0.0)
        share = np.clip(1 - outside / (self.blend or SUDDEN), 0, 1)
        return share * share * (3 - 2 * share)

    def key_frames(self) -> np.ndarray:
        """The frames a track must have keys on to follow the change: every whole one of the blends, and the edges."""
        if self.mode == "clip":
            return np.array([0.0, self.last])
        fade = self.blend or SUDDEN
        steps = np.arange(0, fade + 1e-9) if self.blend else np.array([0.0, SUDDEN])
        frames = np.concatenate([self.start - steps, self.end + steps])
        return np.unique(frames[(frames >= 0) & (frames <= self.last)])

    def words(self) -> str:
        """The span in words, for the summary."""
        if self.mode == "clip":
            return "whole clip"
        return f"frame {self.start:g}" if self.start == self.end else f"frames {self.start:g} to {self.end:g}"

    def as_json(self) -> dict[str, Any]:
        """The span as it was sent."""
        if self.mode == "clip":
            return {"mode": "clip", "blend": 0}
        if self.mode == "frame":
            return {"mode": "frame", "frame": self.start, "blend": self.blend}
        return {"mode": "range", "start": self.start, "end": self.end, "blend": self.blend}


class BoneChange:
    """What is done to one bone: a turn in its own frame, a move in its parent's, or both."""

    def __init__(self, change: Any) -> None:
        """Check what the page sent."""
        if not isinstance(change, dict) or not isinstance(change.get("bone"), str):
            raise ForgeError("Each change must name a bone.")
        self.bone: str = change["bone"]
        rotation = self._numbers(change.get("rotation"), 4, "rotation")
        self.move = self._numbers(change.get("translation"), 3, "translation")
        self.turn: np.ndarray | None = None
        if rotation is not None:
            length = float(np.linalg.norm(rotation))
            if abs(length - 1) > 0.01:
                raise ForgeError(f"The rotation of {self.bone} is not a unit quaternion.")
            self.turn = rotation / length * (1 if rotation[3] >= 0 else -1)
            if np.linalg.norm(self.turn[:3]) < NO_TURN:
                self.turn = None
        if self.move is not None and not self.move.any():
            self.move = None
        # How far the move goes in the world, in metres, once `measure_move` has worked it out.
        self.distance = 0.0

    def _numbers(self, value: Any, count: int, what: str) -> np.ndarray | None:
        """A list of so many numbers, or a refusal; None when it was left out."""
        if value is None:
            return None
        if not isinstance(value, list) or len(value) != count:
            raise ForgeError(f"The {what} of {self.bone} must be {count} numbers.")
        if not all(type(number) in (int, float) and math.isfinite(number) for number in value):
            raise ForgeError(f"The {what} of {self.bone} must be {count} numbers.")
        return np.array(value, dtype=np.float64)

    def measure_move(self, parent: np.ndarray) -> None:
        """Work out how far the move goes and refuse one that goes too far. `parent` takes the parent's units to metres."""
        if self.move is None:
            return
        self.distance = float(np.linalg.norm(parent @ self.move))
        if not self.distance <= FARTHEST_MOVE:
            raise ForgeError(f"The move of {self.bone} is too far.")

    def apply(self, path: str, values: np.ndarray, weights: np.ndarray) -> np.ndarray:
        """Change the values of the bone's rotation or translation track, one row per weight."""
        if path == "translation":
            return values + weights[:, None] * self.move
        still = np.tile([0.0, 0.0, 0.0, 1.0], (len(values), 1))
        return multiply(values, slerp_rows(still, np.tile(self.turn, (len(values), 1)), weights))

    def paths(self) -> list[str]:
        """The tracks it changes."""
        return [path for path, given in (("rotation", self.turn), ("translation", self.move)) if given is not None]

    def words(self) -> str:
        """The change in words, such as "forearm.L twisted 12°"."""
        parts = []
        if self.turn is not None:
            sine = float(np.linalg.norm(self.turn[:3]))
            axis = self.turn[:3] / sine
            degrees = math.degrees(2 * math.atan2(sine, float(self.turn[3])))
            along = int(np.abs(axis).argmax())
            is_pure = abs(axis[along]) > 0.999
            parts.append(f"{NAMED_AXES[along] if is_pure else 'turned'} {degrees * (np.sign(axis[along]) if is_pure else 1):.3g}°")
        if self.move is not None:
            parts.append(f"moved {self.distance * 100:.3g} cm")
        return f"{self.bone} {' and '.join(parts)}"

    def as_json(self) -> dict[str, Any]:
        """The change as numbers, for the engine and the record."""
        given = {"rotation": self.turn, "translation": self.move}
        return {"bone": self.bone, **{key: value.tolist() for key, value in given.items() if value is not None}}


def read_changes(changes: Any) -> list[BoneChange]:
    """Check the list of changes: one for a bone at most, and each doing something."""
    if not isinstance(changes, list) or not changes:
        raise ForgeError("A pose needs at least one bone to change.")
    read = [change for change in map(BoneChange, changes) if change.paths()]
    if not read:
        raise ForgeError("This pose changes nothing.")
    names = [change.bone for change in read]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ForgeError(f"The pose changes {', '.join(twice)} more than once.")
    return read


def with_keys(frames: np.ndarray, wanted: np.ndarray) -> np.ndarray:
    """A track's key frames with the wanted ones added, but for those it already has."""
    lacking = [frame for frame in wanted if np.abs(frames - frame).min() > SAME_FRAME]
    return np.sort(np.concatenate([frames, lacking]))
