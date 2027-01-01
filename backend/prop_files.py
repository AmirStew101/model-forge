"""Find the GLBs of a model's props: in its own folder, its events file's, and one that was given for it. Nowhere else."""
import heapq
import json
import os
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.common import ForgeError
from backend.glb import JSON_CHUNK, Glb

# How many GLBs of one folder are looked into, by name.
MOST_OPENED = 50


def check_folder(text: str) -> str | None:
    """The full path of a folder to look for props in, once checked, or None when it is left empty."""
    text = text.strip().strip('"')
    if not text:
        return None
    path = Path(text)
    if not path.is_absolute():
        raise ForgeError("Give the full path of the props folder, starting with the drive.")
    if not path.is_dir():
        raise ForgeError(f"There is no folder at {path}")
    return str(path)


def folders_of(record: dict[str, Any]) -> list[Path]:
    """The folders a model's props are looked for in, in order; each once, and only those that are there."""
    source = record["source"]
    named = [Path(path).parent for path in (source["glb"], source["events"]) if path]
    if record.get("props_folder"):
        named.append(Path(record["props_folder"]))
    return list(dict.fromkeys(folder.resolve() for folder in named if folder.is_dir()))


def file_of(thing: str, folders: list[Path], model: Path) -> Path | None:
    """The first <thing>.glb in these folders that can be read, or None.

    A thing whose name leads out of a folder has none, and the model's own file is never its prop.
    """
    if Path(thing).name != thing:
        return None
    paths = (folder / f"{thing}.glb" for folder in folders)
    return next((path for path in paths if is_allowed(path, folders, model) and is_whole(path)), None)


def plain_objects(folders: list[Path], model: Path, is_known: Callable[[Path], bool]) -> tuple[list[Path], bool]:
    """The GLBs in these folders that are things and no characters, and whether a folder has more than were looked at.

    The model's own file and the ones that are known already are left out.
    """
    found, has_more = [], False
    for folder in folders:
        try:
            with os.scandir(folder) as listed:
                paths = [folder / entry.name for entry in listed if entry.name.lower().endswith(".glb")]
        except OSError:
            continue
        others = [path for path in paths if not is_own(path, model) and not is_known(path)]
        first = heapq.nsmallest(MOST_OPENED, others, key=lambda path: path.name.lower())
        has_more = has_more or len(others) > len(first)
        found += [path for path in first if is_allowed(path, folders, model) and is_plain(path)]
    return found, has_more


def is_own(path: Path, model: Path) -> bool:
    """Whether a GLB is the model's own file, or the one that was exported beside it from its Blender file."""
    return path.with_suffix("") == model.resolve().with_suffix("")


def is_allowed(path: Path, folders: list[Path], model: Path) -> bool:
    """Whether a path is a file in one of these folders and not the model's own, also once a link is followed."""
    try:
        place = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return False
    if is_own(path, model) or is_own(place, model) or not place.is_file():
        return False
    return any(place.is_relative_to(folder) for folder in folders)


def is_whole(path: Path) -> bool:
    """Whether a file can be read as a GLB."""
    try:
        with Glb(path):
            return True
    except (ForgeError, OSError, RecursionError):
        return False


def is_plain(path: Path) -> bool:
    """Whether a GLB has meshes but no skin and no clips, by its description alone. One that cannot be read is not."""
    try:
        with path.open("rb") as file:
            magic, _version, _length, size, kind = struct.unpack("<4sIIII", file.read(20))
            if magic != b"glTF" or kind != JSON_CHUNK:
                return False
            doc = json.loads(file.read(size))
    except (OSError, ValueError, struct.error, RecursionError):
        return False
    return isinstance(doc, dict) and bool(doc.get("meshes")) and not doc.get("skins") and not doc.get("animations")
