"""The map a retime moves time by: straight lines between anchors, and an even shift after the last one."""
from typing import Any

import numpy as np

from backend.common import ForgeError

LONGEST_CLIP = 10_000


class TimeMap:
    """Anchors as [old frame, new frame] pairs. The engine's `retime` and the page's preview follow the same rule."""

    def __init__(self, anchors: Any) -> None:
        """Check the anchors: whole frames, starting at [0, 0], rising in both columns, and moving something."""
        if not isinstance(anchors, list) or not anchors:
            raise ForgeError("A retime needs a list of anchors, each an old frame and a new frame.")
        for pair in anchors:
            if not isinstance(pair, list) or len(pair) != 2 or not all(type(frame) is int for frame in pair):
                raise ForgeError("Each anchor must be two whole numbers: the old frame and the new frame.")
        if anchors[0] != [0, 0]:
            raise ForgeError("The first anchor must be frame 0 to frame 0.")
        for before, after in zip(anchors, anchors[1:]):
            if after[0] <= before[0] or after[1] <= before[1]:
                raise ForgeError("The anchors must go forward in both the old and the new frames.")
        if all(old == new for old, new in anchors):
            raise ForgeError("These anchors move nothing.")
        if anchors[-1][1] > LONGEST_CLIP:
            raise ForgeError(f"A clip cannot be longer than {LONGEST_CLIP} frames.")
        self.anchors: list[list[int]] = anchors
        self._old = np.array([old for old, _new in anchors], dtype=np.float64)
        self._new = np.array([new for _old, new in anchors], dtype=np.float64)

    def frames(self, frames: np.ndarray) -> np.ndarray:
        """Move frames, which may be fractions."""
        inside = np.interp(frames, self._old, self._new)
        return inside + np.maximum(frames - self._old[-1], 0)

    def frame(self, frame: float) -> float:
        """Move one frame."""
        return float(self.frames(np.array([frame], dtype=np.float64))[0])

    def whole(self, frame: float) -> int:
        """Move one frame to the nearest whole one; a half goes up, as in the page."""
        return int(np.floor(self.frame(frame) + 0.5))

    def seconds(self, times: np.ndarray, fps: float) -> np.ndarray:
        """Move times in seconds."""
        return self.frames(times * fps) / fps
