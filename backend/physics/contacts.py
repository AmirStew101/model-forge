"""Which parts touch the floor at each sample, and which of them hold still on it."""
from dataclasses import dataclass
from types import ModuleType

import numpy as np

from backend.physics.body import Part


@dataclass
class Contact:
    """One part against the floor at every sample."""

    height: np.ndarray
    touching: np.ndarray
    planted: np.ndarray
    # Points of the part over the floor plan, shaped (samples, points, 2), and which are the footprint.
    points: np.ndarray
    printed: np.ndarray


def follow_part(
    part: Part,
    world: np.ndarray,
    offset: np.ndarray,
    seconds: np.ndarray,
    floor: float,
    limits: dict[str, float],
    glbread: ModuleType,
) -> Contact:
    """Measure one part: how high its lowest point is, and whether what is on the floor moves over it."""
    height = part.surface.lowest(world)[0] - floor
    places = glbread.skin_positions(world, *part.skin)
    points = places[:, :, [0, 2]] + offset[:, None]
    above = places[:, :, 1] - floor
    printed = above <= np.maximum(above.min(axis=1), 0)[:, None] + limits["footprint_m"] + part.sole
    speed = ground_speed(points, printed, seconds)
    touching = hold(height < limits["contact_m"], height < limits["leave_m"])
    planted = hold(
        (height < limits["contact_m"]) & (speed < limits["still_mps"]),
        (height < limits["leave_m"]) & (speed < limits["leave_mps"]),
    )
    return Contact(height, touching, planted, points, printed)


def ground_speed(points: np.ndarray, printed: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    """How fast the footprint moves over the floor at every sample, in metres per second.

    The slower of the steps before and after a sample counts, so a foot is still from the sample it lands on. The
    slowest quarter of the points speaks for the part: a foot that turns on its ball is planted on its ball.
    """
    if len(seconds) < 2:
        return np.zeros(len(seconds))
    steps = np.linalg.norm(np.diff(points, axis=0), axis=2) / np.diff(seconds)[:, None]
    speeds = np.minimum(np.concatenate([steps[:1], steps]), np.concatenate([steps, steps[-1:]]))
    speeds[~printed] = np.inf
    ordered = np.sort(speeds, axis=1)
    return ordered[np.arange(len(ordered)), printed.sum(axis=1) // 4]


def hold(starts: np.ndarray, stays: np.ndarray) -> np.ndarray:
    """A state that begins where starts is true and lasts while stays is, so it does not flicker at a limit."""
    out, on = np.zeros(len(starts), bool), False
    for i in range(len(starts)):
        on = bool(starts[i] or (on and stays[i]))
        out[i] = on
    return out
