"""The centre of mass, the polygon the character stands on, and how far the one is inside the other."""
import numpy as np

from backend.physics.contacts import Contact
from backend.physics.mass import Masses

# Corners of the polygon that move its edge less than this are dropped.
FLAT = 0.002
# The hull is taken over the outermost points in this many directions, which is right to under a millimetre.
ANGLES = np.arange(64) * 2 * np.pi / 64
DIRECTIONS = np.stack([np.cos(ANGLES), np.sin(ANGLES)])


def centre_of_mass(world: np.ndarray, masses: Masses) -> np.ndarray:
    """The centre of mass at every sample: every bone's middle carried by the bone, weighed together."""
    bones = np.flatnonzero(masses.share > 0)
    carriers = world[:, bones]
    middles = np.einsum("tbij,bj->tbi", carriers[..., :3, :3], masses.centre[bones]) + carriers[..., :3, 3]
    return np.einsum("tbi,b->ti", middles, masses.share[bones])


def support_polygons(contacts: dict[str, Contact], samples: int) -> list[np.ndarray | None]:
    """The polygon under every part on the floor at every sample.

    A part that slides or rolls off its toes carries weight too, so it need not be planted.
    """
    out: list[np.ndarray | None] = []
    for i in range(samples):
        held = [contact.points[i][contact.printed[i]] for contact in contacts.values() if contact.touching[i]]
        out.append(hull(np.concatenate(held)) if held else None)
    return out


def hull(points: np.ndarray) -> np.ndarray:
    """The convex hull of points on the floor, corner after corner."""
    outermost = np.unique((points @ DIRECTIONS).argmax(axis=0))
    ordered = sorted(set(map(tuple, np.round(points[outermost].astype(float), 5).tolist())))
    if len(ordered) < 3:
        return np.array(ordered)
    corners = np.array(half_hull(ordered)[:-1] + half_hull(ordered[::-1])[:-1])
    return drop_flat_corners(corners)


def half_hull(ordered: list[tuple[float, ...]]) -> list[tuple[float, ...]]:
    """One side of the hull of points in order, turning only one way."""
    side: list[tuple[float, ...]] = []
    for point in ordered:
        while len(side) > 1 and turn(side[-2], side[-1], point) <= 0:
            side.pop()
        side.append(point)
    return side


def turn(a: tuple[float, ...], b: tuple[float, ...], c: tuple[float, ...]) -> float:
    """Positive when the way from a over b to c turns left."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def drop_flat_corners(corners: np.ndarray) -> np.ndarray:
    """The polygon without the corners that hardly stand out from the line between their neighbours."""
    kept = corners.tolist()
    i = 0
    while len(kept) > 3 and i < len(kept):
        before, after = np.array(kept[i - 1]), np.array(kept[(i + 1) % len(kept)])
        if to_segments(np.array(kept[i]), before[None], after[None])[0] < FLAT:
            kept.pop(i)
        else:
            i += 1
    return np.array(kept)


def to_segments(point: np.ndarray, starts: np.ndarray, ends: np.ndarray) -> np.ndarray:
    """The distance from a point to each of some line segments."""
    return np.linalg.norm(point - nearest_on(point, starts, ends), axis=1)


def nearest_on(point: np.ndarray, starts: np.ndarray, ends: np.ndarray) -> np.ndarray:
    """The nearest point of each of some line segments."""
    along = ends - starts
    length = np.maximum((along * along).sum(axis=1), 1e-18)
    part = np.clip(((point - starts) * along).sum(axis=1) / length, 0, 1)
    return starts + part[:, None] * along


def margin(point: np.ndarray, polygon: np.ndarray) -> tuple[float, np.ndarray]:
    """How far a point is inside a polygon, negative outside, and the way from its nearest edge to the point."""
    ends = np.roll(polygon, -1, axis=0)
    away = point - nearest_on(point, polygon, ends)
    distances = np.linalg.norm(away, axis=1)
    nearest = int(distances.argmin())
    sides = (ends[:, 0] - polygon[:, 0]) * (point[1] - polygon[:, 1]) \
        - (ends[:, 1] - polygon[:, 1]) * (point[0] - polygon[:, 0])
    inside = len(polygon) > 2 and bool((sides >= 0).all())
    return float(distances[nearest]) * (1 if inside else -1), away[nearest]
