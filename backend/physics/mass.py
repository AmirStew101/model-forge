"""How heavy each bone is and where its weight sits, from the skinned meshes."""
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from backend.physics.config import PhysicsError

CELLS_ACROSS = 100
# When more than this share of the cubes that seem to be inside is in doubt, there is no volume to trust.
MOST_DOUBT = 0.1
# The cells that keep one vertex each when looking for the nearest are this much larger than the cubes.
COARSER = 2
REGIONS = {
    "tail": re.compile(r"tail"),
    "legs": re.compile(r"leg|thigh|shin|calf|knee|foot|feet|toe|paw|hoof"),
    "arms": re.compile(r"arm(?!ature)|elbow|hand|finger|shoulder|collar|clavicle"),
    "head": re.compile(r"head|neck"),
}


@dataclass
class Masses:
    """Every node's share of the mass, where that mass sits in the node's own space, and how it was found."""

    share: np.ndarray
    centre: np.ndarray
    method: str
    regions: dict[str, float]
    # The size of what was weighed, to weigh props against: cubic metres, None when only the surface could be used,
    # and square metres.
    volume: float | None
    area: float


@dataclass
class Skin:
    """Skinned vertices in the rest pose, with the triangles over them."""

    points: np.ndarray
    joints: np.ndarray
    weights: np.ndarray
    triangles: np.ndarray


def measure_masses(glb: Any, skin: Skin, table: dict[str, float]) -> Masses:
    """Share the mass over the bones: by volume when the meshes are closed, else by surface, then by the table."""
    solid = volume_of(skin.points, skin.triangles)
    areas = vertex_areas(skin.points, skin.triangles)
    if solid is None:
        method = "surface"
        points, joints, weights, amounts = skin.points, skin.joints, skin.weights, areas
    else:
        method = "volume"
        points = solid[0]
        nearest = nearest_vertices(points, skin)
        joints, weights = skin.joints[nearest], skin.weights[nearest]
        amounts = np.ones(len(points))
    share, centre = gather(glb, points, joints, weights, amounts)
    if table:
        share = apply_table(glb, share, table)
        method = f"table over {method}"
    names = region_names(glb)
    regions = {name: round(float(share[names == name].sum()), 4) for name in ("head", "torso", "arms", "legs", "tail")}
    return Masses(share, centre, method, regions, solid[1] if solid else None, float(areas.sum()))


def gather(
    glb: Any,
    points: np.ndarray,
    joints: np.ndarray,
    weights: np.ndarray,
    amounts: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Add up what each bone carries and the middle of it in the bone's own space."""
    nodes = len(glb.names)
    inverse = np.linalg.inv(glb.rest_world())
    total, moment = np.zeros(nodes), np.zeros((nodes, 3))
    for k in range(joints.shape[1]):
        bone, carried = joints[:, k], weights[:, k] * amounts
        local = np.einsum("vij,vj->vi", inverse[bone, :3, :3], points) + inverse[bone, :3, 3]
        total += np.bincount(bone, weights=carried, minlength=nodes)
        for axis in range(3):
            moment[:, axis] += np.bincount(bone, weights=carried * local[:, axis], minlength=nodes)
    if total.sum() <= 0:
        raise PhysicsError("The model's meshes have no surface to weigh.")
    return total / total.sum(), moment / np.where(total > 0, total, 1)[:, None]


def apply_table(glb: Any, share: np.ndarray, table: dict[str, float]) -> np.ndarray:
    """Give the named bones the shares of the table; what is left is spread as it was measured."""
    unknown = sorted(name for name in table if name not in glb.index)
    if unknown:
        raise PhysicsError(f"The mass table names a bone the model does not have: {', '.join(unknown)}.")
    given = sum(table.values())
    if min(table.values()) < 0 or not 0 < given <= 1 + 1e-6:
        raise PhysicsError("The shares in the mass table must be 0 or more and add up to 1 or less.")
    group: list[str | None] = [None] * len(glb.names)
    for i in glb.order:
        parent = glb.parent[i]
        group[i] = glb.names[i] if glb.names[i] in table else group[parent] if parent >= 0 else None
    groups = np.array(group, dtype=object)
    out = np.zeros_like(share)
    for name, wanted in [*table.items(), (None, 1 - given)]:
        mine = groups == name
        measured = share[mine].sum()
        if measured > 0:
            out[mine] = share[mine] * wanted / measured
        elif name is not None:
            out[glb.index[name]] = wanted
    return out / out.sum()


def region_names(glb: Any) -> np.ndarray:
    """The part of the body every node belongs to, by its own name or the nearest one above it that says."""
    out = np.full(len(glb.names), "torso", dtype=object)
    for i in glb.order:
        said = next((region for region, words in REGIONS.items() if words.search(glb.names[i].lower())), None)
        out[i] = said or (out[glb.parent[i]] if glb.parent[i] >= 0 else "torso")
    return out


def surface_area(points: np.ndarray, triangles: np.ndarray) -> float:
    """The whole surface of a mesh."""
    return float(vertex_areas(points, triangles).sum())


def vertex_areas(points: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """A third of the area of every triangle for each of its corners."""
    corners = points[triangles]
    areas = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2
    return np.bincount(triangles.ravel(), weights=np.repeat(areas / 3, 3), minlength=len(points))


def volume_of(points: np.ndarray, triangles: np.ndarray) -> tuple[np.ndarray, float] | None:
    """The middles of the small cubes inside a mesh and their volume, or None when it is too open to have an inside.

    A ray along each of the three axes votes on every cube; one that went in and never came out passed a hole and
    has no vote. Most votes decide, which overlapping parts and holes hidden under clothes survive. A tie is inside:
    a ray through two holes says outside by mistake, and nothing makes one say inside by mistake.
    """
    corners = points[triangles]
    low, high = corners.min(axis=(0, 1)), corners.max(axis=(0, 1))
    cell = float((high - low).max()) / CELLS_ACROSS
    if cell <= 0:
        return None
    shape = np.maximum(np.ceil((high - low) / cell).astype(int), 1)
    votes, voters = np.zeros(shape, int), np.zeros(shape, int)
    for axis in range(3):
        order = [(axis + 1) % 3, (axis + 2) % 3, axis]
        inside, closed = fill_columns((corners[:, :, order] - low[order]) / cell, shape[order])
        votes += np.moveaxis(inside & closed, [0, 1, 2], order)
        voters += np.moveaxis(np.broadcast_to(closed, inside.shape), [0, 1, 2], order)
    chosen = (votes > 0) & (2 * votes >= voters)
    doubtful = (chosen & (2 * votes == voters)) | (voters == 0)
    if not chosen.any() or doubtful.sum() > MOST_DOUBT * chosen.sum():
        return None
    return low + (np.argwhere(chosen) + 0.5) * cell, float(chosen.sum()) * cell ** 3


def fill_columns(corners: np.ndarray, shape: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Which cubes lie inside, by one ray up the middle of each column, and which rays came out again.

    Corners are in cubes, with the ray along the last axis.
    """
    wide, tall, deep = (int(size) for size in shape)
    triangle, column = columns_under(corners, wide, tall)
    # A tiny shift keeps the rays off shared edges.
    u = column // tall + 0.5 + 1.3e-5 - corners[triangle, 0, 0]
    v = column % tall + 0.5 + 2.7e-5 - corners[triangle, 0, 1]
    first = (corners[:, 1] - corners[:, 0])[triangle]
    second = (corners[:, 2] - corners[:, 0])[triangle]
    area = first[:, 0] * second[:, 1] - second[:, 0] * first[:, 1]
    safe = np.where(np.abs(area) > 1e-12, area, np.inf)
    a = (u * second[:, 1] - second[:, 0] * v) / safe
    b = (first[:, 0] * v - u * first[:, 1]) / safe
    hit = (a >= 0) & (b >= 0) & (a + b <= 1) & np.isfinite(safe)
    height = corners[triangle, 0, 2] + a * first[:, 2] + b * second[:, 2]
    # The first cube whose middle is above the crossing.
    level = np.clip(np.ceil(height[hit] - 0.5).astype(int), 0, deep)
    turns = np.zeros((wide * tall, deep + 1), int)
    np.add.at(turns, (column[hit], level), np.sign(area[hit]).astype(int))
    winding = turns.cumsum(axis=1)
    inside = (winding[:, :deep] != 0).reshape(wide, tall, deep)
    return inside, (winding[:, -1] == 0).reshape(wide, tall, 1)


def columns_under(corners: np.ndarray, wide: int, tall: int) -> tuple[np.ndarray, np.ndarray]:
    """Every pair of a triangle and a column whose middle can lie under it. Most small triangles have none."""
    flat = corners[:, :, :2]
    # The rays are shifted a little up from the middles.
    first = np.maximum(np.ceil(flat.min(axis=1) - 0.5 - 1e-4).astype(int), 0)
    last = np.minimum(np.floor(flat.max(axis=1) - 0.5).astype(int), np.array([wide, tall]) - 1)
    over = np.flatnonzero((last >= first).all(axis=1))
    first, span = first[over], (last - first + 1)[over]
    count = span[:, 0] * span[:, 1]
    which = np.repeat(np.arange(len(over)), count)
    step = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    column = (first[which, 0] + step // span[which, 1]) * tall + first[which, 1] + step % span[which, 1]
    return over[which], column


def nearest_vertices(points: np.ndarray, skin: Skin) -> np.ndarray:
    """The vertex nearest to each point, among one vertex in each small cell."""
    used = np.unique(skin.triangles)
    cell = float(np.ptp(skin.points[used], axis=0).max()) / CELLS_ACROSS * COARSER
    kept = used[np.unique(np.floor(skin.points[used] / cell).astype(int), axis=0, return_index=True)[1]]
    # Single precision from a nearby origin is far finer than the cells.
    origin = points.mean(axis=0)
    vertices = (skin.points[kept] - origin).astype(np.float32)
    places = (points - origin).astype(np.float32)
    squares = (vertices * vertices).sum(axis=1)
    out = np.empty(len(points), int)
    for start in range(0, len(points), 2048):
        block = places[start:start + 2048]
        out[start:start + 2048] = (squares - 2 * block @ vertices.T).argmin(axis=1)
    return kept[out]
