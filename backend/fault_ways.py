"""Which faults the app can offer to fix by itself, and the reading of a fault and a GLB that this takes.

A way is offered only where the app's own edits remove the fault without anybody judging the motion by eye. Whether it works
on this very clip is found out by fault_fix.py, when it is asked for.
"""
import math
import re
from typing import Any

import numpy as np

from backend.common import ForgeError
from backend.fault_text import NUMBER, read_seam
from backend.glb import Glb
from backend.pose_change import multiply

Fault = dict[str, Any]

# The measures of one joint that turning that joint changes. The others tie several joints together.
TURNED = frozenset({
    "turn", "elbow_bend", "elbow_sideways", "forearm_roll", "wrist_nod", "wrist_tilt", "wrist_ellipse", "wrist_twist", "curl",
    "spread", "twist", "thumb_curl", "thumb_spread", "thumb_twist", "spread_of_allowed",
})
# A single bad key: how far it stands out at least, and how much nearer its neighbours are to each other than to it.
LEAST_SPIKE = 10.0
SPIKE_RATIO = 4
FIRST_MOVE = re.compile(rf"first moves f({NUMBER}), hits f({NUMBER})")
STRIKES = re.compile(rf"strikes from f({NUMBER})\)")

class Ways:
    """Tells for the faults of one GLB which way there is to remove each. It reads the open file once for all of them."""

    def __init__(self, glb: Glb, legs: set[str], fps: float) -> None:
        """Find the bones that one of these legs and feet hangs on."""
        self._glb, self._fps = glb, fps
        nodes = glb.doc["nodes"]
        above = {nodes[child].get("name", str(child)): node.get("name", str(number))
                 for number, node in enumerate(nodes) for child in node.get("children", [])}
        # Turning one of these would move a foot off its place, and no edit by hand holds it there.
        self._under_feet: set[str] = set()
        for name in sorted(legs):
            while name is not None and name not in self._under_feet:
                self._under_feet.add(name)
                name = above.get(name)

    def find(self, clip: str, fault: Fault) -> str | None:
        """The way to remove a fault for certain, or None."""
        check, what = fault["check"], fault["what"]
        if (check == "limit" and what in TURNED) or (check == "jaw" and what in ("opening", "not shut")):
            is_known = len(fault["parts"]) == 1 and fault["range"] and fault["frames"] and "value" in fault
            return "turn" if is_known and fault["parts"][0] not in self._under_feet else None
        if check == "limit" and what == "slid":
            return "move" if len(fault["parts"]) == 1 and fault["frames"] else None
        if (check, what) in (("loop", "loop seam"), ("join", "start"), ("join", "end")):
            return "close" if read_seam(fault["text"]) else None
        if check == "pop" and what == "turns" and fault["parts"]:
            return "key" if bad_key(self._glb, clip, fault["parts"][0], fault["frame"], self._fps) else None
        if check == "tell" and what in ("tell", "striking"):
            return "retime" if stretch_of(fault) else None
        if check == "events" and what in ("outside", "last frame"):
            return "events"
        return None


def stretch_of(fault: Fault) -> tuple[int, int] | None:
    """The whole frames between which an attack winds up: from its first movement to where it strikes, or else hits."""
    strikes = STRIKES.search(fault["text"])
    moves = FIRST_MOVE.search(fault["text"])
    if moves is None:
        if strikes is None or not fault["frames"]:
            return None
        start, end = fault["frames"][0], float(strikes[1])
    else:
        start, end = float(moves[1]), float(moves[2])
        if strikes and start < float(strikes[1]) < end:
            end = float(strikes[1])
    first, last = math.floor(start), math.floor(end)
    return (first, last) if last > first else None


def angle(first: np.ndarray, second: np.ndarray) -> float:
    """Degrees between two quaternions."""
    return math.degrees(2 * math.acos(min(1.0, abs(float(first @ second)))))


def turn_between(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """The turn that takes one pose of a bone to another, in the bone's own frame."""
    back = first * np.array([-1.0, -1.0, -1.0, 1.0])
    turn = multiply(back[None], second[None])[0]
    return turn if turn[3] >= 0 else -turn


def bad_key(glb: Glb, clip: str, bone: str, near: float, fps: float) -> tuple[int, np.ndarray] | None:
    """The one key of a bone that stands out between the keys a frame before and after it, and the turn that puts it between.

    None when the bone does not go out and come back within those two frames: which side of a jump is right, nobody can tell.
    """
    animation = next((animation for animation in glb.animations if animation.name == clip), None)
    channels = animation.channels if animation else []
    channel = next((item for item in channels if item.node == bone and item.path == "rotation"), None)
    if channel is None or channel.interpolation != "LINEAR":
        return None
    try:
        frames, values = glb.read(channel.times).ravel() * fps, glb.read(channel.values)
    except ForgeError:
        # Keys the reader cannot read are not offered to be changed, and the fault is listed all the same.
        return None
    best = None
    for place in range(1, len(frames) - 1):
        at = frames[place - 1:place + 2]
        is_near = abs(at[1] - near) <= 2
        if not is_near or np.abs(at - np.round(at)).max() > 0.02 or at[2] - at[0] > 2.1:
            continue
        before, key, after = values[place - 1:place + 2]
        out = min(angle(before, key), angle(key, after))
        if out >= LEAST_SPIKE and out >= SPIKE_RATIO * angle(before, after) and (best is None or out > best[0]):
            middle = before + (after if before @ after >= 0 else -after)
            best = (out, int(round(at[1])), turn_between(key, middle / np.linalg.norm(middle)))
    return best[1:] if best else None
