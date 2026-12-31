"""A character loaded once for all its clips: its masses, the parts that can hold it up, and the rest of it."""
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

from backend.physics.config import PhysicsError
from backend.physics.mass import Masses, Skin, measure_masses, region_names

CHECKER_MODULES = ("glbread", "character", "checks")
FOOT_NAMES = re.compile(r"foot|paw|hoof")
# One point is kept in each cell of this size, of a footprint and of the trunk.
POINT_CELL = 0.015
TRUNK_CELL = 0.01
SOLE_OF_HEIGHT = 0.025


@dataclass
class Part:
    """Some of the character's skin: its exact lowest point, and a thinned set of points to follow."""

    surface: Any
    skin: tuple[np.ndarray, np.ndarray, np.ndarray]
    # How high each point is over the floor when the part stands flat on it: 0 for a point that is not on a sole.
    sole: np.ndarray


@dataclass
class Body:
    """A character ready to be measured."""

    character: Any
    masses: Masses
    contacts: dict[str, Part]
    # The skin that is neither a contact nor the tail: when this touches the floor the body lies on it.
    trunk: Any
    floor: float


_modules: dict[str, dict[str, ModuleType]] = {}
_loaded: dict[str, Body] = {}


def checker_modules(folder: str) -> dict[str, ModuleType]:
    """The checker's own modules, imported from its folder."""
    if folder not in _modules:
        if not (Path(folder) / "glbread.py").is_file():
            raise PhysicsError(f"The animation checker is not at {folder}. Change its folder in the settings.")
        if _modules:
            raise PhysicsError("The checker's folder cannot change while the measurements are loaded.")
        sys.path.insert(0, folder)
        writes, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            _modules[folder] = {name: __import__(name) for name in CHECKER_MODULES}
        finally:
            sys.path.remove(folder)
            sys.dont_write_bytecode = writes
    return _modules[folder]


def load_body(glb_path: str | Path, config: dict[str, Any]) -> Body:
    """Load a character, or return it when it was the last one loaded with the same config."""
    path = Path(glb_path)
    if not path.is_file():
        raise PhysicsError(f"There is no GLB at {path}.")
    key = json.dumps([str(path), path.stat().st_mtime_ns, config], sort_keys=True)
    if key not in _loaded:
        body = build_body(path, config)
        _loaded.clear()
        _loaded[key] = body
    return _loaded[key]


def build_body(path: Path, config: dict[str, Any]) -> Body:
    """Read the files with the checker's loader, weigh the character and find what it can stand on."""
    modules = checker_modules(config["checker_dir"])
    glbread = modules["glbread"]
    try:
        character = modules["character"].Character(path, config["checker"], config["events"])
    except (ValueError, KeyError, OSError) as error:
        raise PhysicsError(f"{path.name} cannot be measured: {error}.") from error
    glb, limits = character.glb, config["thresholds"]
    skin = weighed_skin(character, config, glbread)
    masses = measure_masses(glb, skin, config["mass"])
    floor = float(config["checker"]["floor_y"] if config["floor"] is None else config["floor"])
    sole = limits["sole_m"] if limits["sole_m"] is not None else SOLE_OF_HEIGHT * float(np.ptp(skin.points[:, 1]))
    joints, weights, offsets = (np.concatenate([mesh[key] for mesh in character.meshes])
                                for key in ("joints", "weights", "offsets"))
    main = joints[np.arange(len(joints)), weights.argmax(axis=1)]
    rest = glb.rest_world()
    contacts, others = {}, region_names(glb)[main] != "tail"
    for name, bones in contact_bones(glb, config).items():
        mine = np.isin(main, list(bones))
        if not mine.any():
            raise PhysicsError(f"No skin follows the contact bone {name}.")
        others &= ~mine
        own = joints[mine], weights[mine], offsets[mine]
        points = glbread.skin_positions(rest[None], *own)[0]
        kept = thinned(points, main[mine], POINT_CELL)
        heights = points[kept, 1] - floor
        stands = points[:, 1].min() - floor < limits["leave_m"]
        contacts[name] = Part(
            glbread.Surface(*own, rest),
            tuple(array[kept] for array in own),
            np.where(stands & (heights <= sole), np.maximum(heights, 0), 0),
        )
    return Body(character, masses, contacts, trunk_surface(glbread, joints, weights, offsets, main, others, rest), floor)


def trunk_surface(
    glbread: ModuleType,
    joints: np.ndarray,
    weights: np.ndarray,
    offsets: np.ndarray,
    main: np.ndarray,
    chosen: np.ndarray,
    rest: np.ndarray,
) -> Any:
    """The skin that is no contact and no tail, thinned; None when there is none."""
    if not chosen.any():
        return None
    index = np.flatnonzero(chosen)
    # Its place on its main bone tells which vertices sit together, without posing them all.
    kept = index[thinned(offsets[index, weights[index].argmax(axis=1), :3], main[index], TRUNK_CELL)]
    return glbread.Surface(joints[kept], weights[kept], offsets[kept], rest)


def weighed_skin(character: Any, config: dict[str, Any], glbread: ModuleType) -> Skin:
    """The meshes that weigh something, joined, in the rest pose."""
    wanted = config["mass_meshes"]
    if wanted is None:
        listed = config["checker"].get("collision", {}).get("body_meshes", [])
        chosen = [mesh for mesh in character.meshes if mesh["name"] in listed] or character.meshes
    else:
        chosen = [mesh for mesh in character.meshes if mesh["name"] in wanted]
        if len(chosen) < len(wanted):
            raise PhysicsError(f"mass_meshes names a mesh the model does not have: {', '.join(wanted)}.")
    starts = np.cumsum([0] + [len(mesh["joints"]) for mesh in chosen])
    joints, weights, offsets = (np.concatenate([mesh[key] for mesh in chosen]) for key in ("joints", "weights", "offsets"))
    points = glbread.skin_positions(character.glb.rest_world()[None], joints, weights, offsets)[0]
    triangles = np.concatenate([mesh["triangles"] + start for mesh, start in zip(chosen, starts)])
    return Skin(points, joints, weights, triangles)


def contact_bones(glb: Any, config: dict[str, Any]) -> dict[str, set[int]]:
    """The nodes of every part that can hold the character up, by the name of its bone."""
    named = config["contact_bones"]
    if named is not None:
        unknown = [name for name in named if name not in glb.index]
        if unknown:
            raise PhysicsError(f"contact_bones names a bone the model does not have: {', '.join(unknown)}.")
        return {name: below(glb, name) for name in named}
    checker = config["checker"]
    found = {leg["ankle"]: {glb.index[bone] for bone in leg["sole"]} for leg in checker["legs"]}
    found.update({arm["hand"]: below(glb, arm["hand"]) for arm in checker["arms"]})
    if not found:
        feet = [i for i, name in enumerate(glb.names) if FOOT_NAMES.search(name.lower())]
        tops = [i for i in feet if glb.parent[i] not in feet and i in set(joints_of(glb))]
        found = {glb.names[i]: below(glb, glb.names[i]) for i in tops}
    if not found:
        raise PhysicsError("No foot was found. Name the bones that can hold the model up under contact_bones in its physics config.")
    return found


def joints_of(glb: Any) -> list[int]:
    """The nodes that are bones of a skin."""
    return [joint for skin in glb.doc.get("skins", []) for joint in skin["joints"]]


def below(glb: Any, name: str) -> set[int]:
    """A node and everything under it."""
    out = {glb.index[name]}
    for i in glb.order:
        if glb.parent[i] in out:
            out.add(i)
    return out


def thinned(points: np.ndarray, main: np.ndarray, cell: float) -> np.ndarray:
    """The lowest vertex of each small cell and bone."""
    lowest_first = np.argsort(points[:, 1], kind="stable")
    cells = np.floor((points - points.min(axis=0)) / cell).astype(np.int64)[lowest_first]
    wide, tall, deep = (int(size) for size in cells.max(axis=0) + 1)
    # One number for each cell and bone, which is far quicker to sort than a row.
    keys = ((main[lowest_first] * wide + cells[:, 0]) * tall + cells[:, 1]) * deep + cells[:, 2]
    return lowest_first[np.unique(keys, return_index=True)[1]]
