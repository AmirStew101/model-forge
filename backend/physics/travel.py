"""What the game adds to a clip that is animated in place."""
import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import numpy as np

from backend.physics.body import Body, checker_modules

# The events file's axes are Blender's: +X is the character's left and -Y its front.
AXES = {"X": (1.0, 0.0), "Y": (0.0, -1.0)}
PIECE = re.compile(r"(\d+(?:\.\d+)?) m on (\d+)\.\.(\d+)")


@dataclass
class Travel:
    """Metres added at every sample along the GLB's x and z, and where that was read."""

    offset: np.ndarray
    source: str | None
    approximate: bool = False


def find_travel(body: Body, config: dict[str, Any], clip: str, frames: np.ndarray) -> Travel:
    """A clip's travel from the first of these that gives it: physics config, events' table, checker, events' total."""
    character = body.character
    described = character.info(clip).get("travel") or {}
    if clip in config["travel"]:
        listed = config["travel"][clip]
        return Travel(from_table(listed, frames), "physics config" if listed else None)
    if described.get("cumulative_m"):
        return Travel(from_table(described["cumulative_m"], frames), "events file")
    sampled = SimpleNamespace(character=character, name=clip, frames=frames)
    forward = checker_modules(config["checker_dir"])["checks"].travel(sampled)
    if np.any(forward):
        return Travel(np.stack([np.zeros(len(frames)), forward], axis=1), "checker config")
    return from_total(described, frames)


def from_table(listed: list[dict[str, float]], frames: np.ndarray) -> np.ndarray:
    """Travel given as metres to the left and forward since the start, at some frames."""
    if not listed:
        return np.zeros((len(frames), 2))
    keys = [entry["frame"] for entry in listed]
    return np.stack([np.interp(frames, keys, [entry.get(side, 0.0) for entry in listed])
                     for side in ("left", "forward")], axis=1)


def from_total(described: dict[str, Any], frames: np.ndarray) -> Travel:
    """Travel given as a distance along an axis between two frames.

    Its curve is in words. The words are followed when they give distances over frames that add up to the total;
    else the distance is spread with a soft start and stop, and marked approximate.
    """
    start, end, metres = (described.get(key) for key in ("start", "end", "metres"))
    axis = str(described.get("axis", ""))
    numbers = all(isinstance(value, (int, float)) for value in (start, end, metres))
    if not numbers or not metres or end <= start or axis[-1:] not in AXES:
        return Travel(np.zeros((len(frames), 2)), None)
    pieces = [tuple(map(float, piece)) for piece in PIECE.findall(described.get("curve", ""))]
    exact = bool(pieces) and abs(sum(piece[0] for piece in pieces) - metres) < 0.01
    along = sum(distance * smooth((frames - first) / max(last - first, 1e-6))
                for distance, first, last in (pieces if exact else [(metres, start, end)]))
    sign = -1.0 if axis.startswith("-") else 1.0
    return Travel(along[:, None] * np.array(AXES[axis[-1]]) * sign, "events file", not exact)


def smooth(part: np.ndarray) -> np.ndarray:
    """A soft start and stop from 0 to 1."""
    held = np.clip(part, 0, 1)
    return held * held * (3 - 2 * held)
