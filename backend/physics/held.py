"""The props a clip holds: how heavy each is beside the body, and where its middle is at every sample."""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from backend.common import read_json, write_json
from backend.physics.body import Body, checker_modules
from backend.physics.config import PhysicsError
from backend.physics.mass import surface_area, volume_of

# Raise this when the way a prop is measured changes, so that weights kept from before are not used.
MEASURED_BY = 1
# A prop's volume, surface and middle in its own space, by its file and the file's date.
_weighed: dict[tuple[str, int], tuple[float | None, float, np.ndarray]] = {}


@dataclass
class HeldProp:
    """One prop: its mass as a share of the body's, its middle, and at which samples it is held."""

    name: str
    share: float
    places: np.ndarray
    held: np.ndarray


def held_props(
    body: Body,
    config: dict[str, Any],
    clip: str,
    frames: np.ndarray,
    world: np.ndarray,
) -> tuple[list[HeldProp], list[str]]:
    """The props the clip's timeline puts on bones, and the names of things held that cannot be weighed."""
    timeline = config["held"].get(clip)
    found: list[HeldProp] = []
    unweighed: set[str] = set()
    if not timeline or config["prop_density"] == 0:
        return found, []
    index = body.character.glb.index
    for bone in timeline["start"]:
        things = held_on(timeline, bone, frames)
        for thing in sorted({name for name in things if name}):
            shown = np.array([name == thing for name in things])
            prop = next((p for p in config["props"] if p["group"] == thing and p["bone"] == bone), None)
            share, middle = (None, None) if prop is None else weigh(body, config, prop)
            if share is None or bone not in index:
                unweighed.add(thing)
                continue
            placed = np.append(middle, 1.0) @ np.array(prop["matrix"]).T
            found.append(HeldProp(prop["name"], share, world[:, index[bone], :3, :] @ placed, shown))
    return found, sorted(unweighed)


def held_on(timeline: dict[str, Any], bone: str, frames: np.ndarray) -> list[str | None]:
    """What a bone holds at every sample, once every change up to it has happened."""
    changes = sorted((c for c in timeline["changes"] if c["bone"] == bone), key=lambda change: change["frame"])
    starts = [change["frame"] for change in changes]
    things = [timeline["start"][bone], *(change["prop"] for change in changes)]
    return [things[i] for i in np.searchsorted(starts, frames + 1e-6, side="right")]


def weigh(body: Body, config: dict[str, Any], prop: dict[str, Any]) -> tuple[float | None, np.ndarray]:
    """A prop's mass as a share of the body's, by the same measure as the body, and its middle in its own space.

    There is no share when the body is weighed by volume and the prop's mesh has none to trust.
    """
    volume, area, middle = kept_measure(config, prop)
    size = abs(float(np.linalg.det(np.array(prop["matrix"])[:3, :3])))
    if body.masses.volume is not None:
        share = None if volume is None else volume * size / body.masses.volume
    else:
        share = area * size ** (2 / 3) / body.masses.area
    return (None if share is None else share * config["prop_density"]), middle


def kept_measure(config: dict[str, Any], prop: dict[str, Any]) -> tuple[float | None, float, np.ndarray]:
    """What was measured on a prop's file, from the model's file of prop weights when it is there, else measured and kept.

    An entry goes by the prop's `file`, which is named by the hash of its content, so it never grows old. It holds the
    prop's own size, not its share: density, matrix and the body's mass can then change without measuring again.
    """
    if not config["prop_weights"] or "file" not in prop:
        return measure_file(prop["glb"], config["checker_dir"])
    path = Path(config["prop_weights"])
    kept = read_weights(path)
    if prop["file"] not in kept:
        volume, area, middle = measure_file(prop["glb"], config["checker_dir"])
        kept[prop["file"]] = {"volume": volume, "area": area, "centre": middle.tolist()}
        used = {other["file"] for other in config["props"] if "file" in other}
        write_json(path, {"measured_by": MEASURED_BY, "props": {name: kept[name] for name in kept if name in used}})
    entry = kept[prop["file"]]
    return entry["volume"], entry["area"], np.array(entry["centre"])


def read_weights(path: Path) -> dict[str, dict[str, Any]]:
    """The prop weights kept in a file; none when it is missing, damaged or measured in an older way."""
    try:
        kept = read_json(path, {})
        return kept["props"] if kept.get("measured_by") == MEASURED_BY else {}
    except (ValueError, KeyError, AttributeError):
        return {}


def measure_file(path: str, checker_dir: str) -> tuple[float | None, float, np.ndarray]:
    """The volume, or None for an open mesh, the surface and the middle of a prop's GLB."""
    if not Path(path).is_file():
        raise PhysicsError(f"There is no prop file at {path}.")
    key = (path, Path(path).stat().st_mtime_ns)
    if key not in _weighed:
        points, triangles = rest_mesh(checker_modules(checker_dir)["glbread"].Glb(path))
        solid = volume_of(points, triangles)
        middle = points[triangles].mean(axis=(0, 1)) if solid is None else solid[0].mean(axis=0)
        _weighed[key] = (solid[1] if solid else None, surface_area(points, triangles), middle)
    return _weighed[key]


def rest_mesh(glb: Any) -> tuple[np.ndarray, np.ndarray]:
    """Every mesh of a GLB in its rest pose, joined, as points and triangles."""
    world, points, triangles, count = glb.rest_world(), [], [], 0
    for i, node in enumerate(glb.doc["nodes"]):
        if "mesh" not in node:
            continue
        for primitive in glb.doc["meshes"][node["mesh"]]["primitives"]:
            own = glb.accessor(primitive["attributes"]["POSITION"])
            corners = glb.accessor(primitive["indices"])[:, 0].astype(int) if "indices" in primitive else np.arange(len(own))
            points.append(own @ world[i, :3, :3].T + world[i, :3, 3])
            triangles.append(corners.reshape(-1, 3) + count)
            count += len(own)
    if not points:
        raise PhysicsError("A prop's GLB has no mesh.")
    return np.concatenate(points), np.concatenate(triangles)


def add_props(com: np.ndarray, props: list[HeldProp]) -> np.ndarray:
    """The centre of mass of the body and what it holds together."""
    total, moment = np.ones(len(com)), com.copy()
    for prop in props:
        share = prop.share * prop.held
        total += share
        moment += share[:, None] * prop.places
    return moment / total[:, None]


def changes_of(props: list[HeldProp], samples: int) -> np.ndarray:
    """The samples at which something else is held than at the sample before."""
    changed = np.zeros(samples, bool)
    for prop in props:
        changed[1:] |= prop.held[1:] != prop.held[:-1]
    return changed
