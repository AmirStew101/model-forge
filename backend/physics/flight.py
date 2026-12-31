"""The centre of mass through the air against the arc gravity gives it."""
from dataclasses import dataclass

import numpy as np


@dataclass
class Flight:
    """One span in the air: its first and last sample, and how far the centre of mass is from the arc."""

    first: int
    last: int
    deviation: float
    # The sample of the largest deviation, and the way from the arc to the centre of mass there.
    worst: int
    away: np.ndarray
    # How far the centre of mass rises over where it was when the floor was last touched.
    peak: float


def measure_flight(com: np.ndarray, seconds: np.ndarray, first: int, last: int, gravity: float) -> Flight:
    """Compare a span with the one arc that leaves and arrives where and when the centre of mass does."""
    path, time = com[first:last + 1], seconds[first:last + 1]
    away = path - ballistic_arc(path[0], path[-1], time - time[0], gravity)
    distance = np.linalg.norm(away, axis=1)
    worst = int(distance.argmax())
    peak = max(float(path[:, 1].max() - com[max(first - 1, 0), 1]), 0.0)
    return Flight(first, last, float(distance[worst]), first + worst, away[worst], peak)


def ballistic_arc(start: np.ndarray, end: np.ndarray, time: np.ndarray, gravity: float) -> np.ndarray:
    """The path of a thrown body that is at start when time is 0 and at end when it is last."""
    whole = max(float(time[-1]), 1e-9)
    arc = start + (end - start) * (time / whole)[:, None]
    arc[:, 1] += gravity * time * (whole - time) / 2
    return arc
