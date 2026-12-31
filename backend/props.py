"""A model's props: things such as weapons that the page shows on its bones. They never go into a version."""
import math
import re
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any

from backend.common import ForgeError, new_id, source_file
from backend.glb import Glb
from backend.library import Library, copy_file, read_events
from backend.prop_events import ATTACHMENTS

IDENTITY = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
KEPT_FILE = re.compile(r"[0-9a-f]{64}\.glb")


def check_matrix(matrix: Any) -> list[list[float]]:
    """Return a 4 by 4 matrix as numbers, or refuse it."""
    is_square = isinstance(matrix, list) and len(matrix) == 4 and all(isinstance(row, list) and len(row) == 4 for row in matrix)
    if not is_square or not all(type(value) in (int, float) and math.isfinite(value) for row in matrix for value in row):
        raise ForgeError("A prop's matrix must be four rows of four numbers.")
    if matrix[3] != [0, 0, 0, 1]:
        raise ForgeError("The last row of a prop's matrix must be 0, 0, 0, 1.")
    return [[float(value) for value in row] for row in matrix]


def known_file_name(prop: dict[str, Any]) -> str:
    """The name of the file a prop was added from; one made before names were kept is called after its group."""
    return prop.get("file_name") or f"{prop['group']}.glb"


class Props:
    """Adds, lists, changes and removes the props of the models in the library."""

    def __init__(self, library: Library) -> None:
        """Keep the library, whose model records hold the props."""
        self._library = library
        self._lock = threading.RLock()

    def all(self, model_id: str) -> list[dict[str, Any]]:
        """Every prop of a model, with the address of its GLB."""
        return [self._shown(model_id, prop) for prop in self._library.record(model_id).get("props", [])]

    def file(self, model_id: str, prop_id: str) -> Path:
        """The GLB of a prop."""
        prop = self._find(self._library.record(model_id).get("props", []), prop_id)
        return self._folder(model_id) / prop["file"]

    def add(self, model_id: str, name: str, glb: str, bone: str, matrix: Any, group: str | None) -> dict[str, Any]:
        """Add a prop on a bone, copying its GLB into the library."""
        if not name.strip():
            raise ForgeError("Give the prop a name.")
        self._check_bones(model_id, [bone])
        placed = IDENTITY if matrix is None else check_matrix(matrix)
        path = self._checked_glb(glb, "prop's GLB")
        with self._lock:
            prop = self._record(name.strip(), path, self._keep(model_id, path), bone, placed, (group or name).strip())
            self._library.set_props(model_id, [*self._library.record(model_id).get("props", []), prop])
        return self._shown(model_id, prop)

    def add_from_events(self, model_id: str, files: dict[str, str]) -> list[dict[str, Any]]:
        """Make a prop for every thing and bone the events file places, from one GLB for each thing.

        The props it made before for the same things and bones are replaced.
        """
        if not files:
            raise ForgeError("Give the GLB of at least one prop.")
        events_file = self._library.version_folder(model_id, self._library.record(model_id)["current"]) / "events.json"
        places = read_events(events_file).get(ATTACHMENTS, {}) if events_file.is_file() else {}
        if not places:
            raise ForgeError("The current version's events file does not say where props sit.")
        unknown = [name for name in files if name not in places]
        if unknown:
            raise ForgeError(f"The events file has no prop called {', '.join(unknown)}. It has {', '.join(places)}.")
        self._check_bones(model_id, [bone for name in files for bone in places[name]])
        paths = {name: self._checked_glb(glb, f"GLB of {name}") for name, glb in files.items()}
        made = []
        with self._lock:
            for name, path in paths.items():
                kept = self._keep(model_id, path)
                for bone, matrix in places[name].items():
                    made.append(self._record(f"{name} {bone}", path, kept, bone, check_matrix(matrix), name))
            replaced = {(prop["group"], prop["bone"]) for prop in made}
            before = self._library.record(model_id).get("props", [])
            others = [prop for prop in before if (prop["group"], prop["bone"]) not in replaced]
            self._library.set_props(model_id, others + made)
            self._drop_unused(model_id)
        return [self._shown(model_id, prop) for prop in made]

    def change(self, model_id: str, prop_id: str, values: dict[str, Any]) -> dict[str, Any]:
        """Change a prop's name, bone, matrix or group."""
        for key in ("name", "group"):
            if key in values and not (values[key] or "").strip():
                raise ForgeError(f"Give the prop a {key}.")
        if "bone" in values:
            self._check_bones(model_id, [values["bone"]])
        if "matrix" in values:
            values["matrix"] = check_matrix(values["matrix"])
        with self._lock:
            props = self._library.record(model_id).get("props", [])
            prop = self._find(props, prop_id)
            prop["file_name"] = known_file_name(prop)
            prop.update(values)
            self._library.set_props(model_id, props)
        return self._shown(model_id, prop)

    def remove(self, model_id: str, prop_id: str) -> None:
        """Remove a prop, and its GLB when no other prop uses it."""
        with self._lock:
            props = self._library.record(model_id).get("props", [])
            props.remove(self._find(props, prop_id))
            self._library.set_props(model_id, props)
            self._drop_unused(model_id)

    def _folder(self, model_id: str) -> Path:
        """Where a model's prop files are."""
        return self._library.folder(model_id) / "props"

    def _record(
        self,
        name: str,
        source: Path,
        file: str,
        bone: str,
        matrix: list[list[float]],
        group: str,
    ) -> dict[str, Any]:
        """A new prop as the model's record keeps it: `file` is its GLB in the library, made from `source`."""
        kept = {"file": file, "file_name": source.name}
        return {"id": new_id(), "name": name, **kept, "bone": bone, "matrix": matrix, "group": group}

    def _shown(self, model_id: str, prop: dict[str, Any]) -> dict[str, Any]:
        """A prop as the page gets it. Props with the same `file` are the same GLB."""
        return {"file_name": known_file_name(prop), **prop, "glb": f"/api/models/{model_id}/props/{prop['id']}/glb"}

    def _find(self, props: list[dict[str, Any]], prop_id: str) -> dict[str, Any]:
        """The prop with this id."""
        for prop in props:
            if prop["id"] == prop_id:
                return prop
        raise ForgeError("There is no such prop.", 404)

    def _check_bones(self, model_id: str, bones: list[str]) -> None:
        """Refuse a bone the current version does not have."""
        folder = self._library.version_folder(model_id, self._library.record(model_id)["current"])
        with Glb(folder / "model.glb") as glb:
            nodes = {node.get("name") for node in glb.doc["nodes"]}
        unknown = sorted({bone for bone in bones if bone not in nodes})
        if unknown:
            raise ForgeError(f"The current version has no bone called {', '.join(unknown)}.")

    def _checked_glb(self, text: str, what: str) -> Path:
        """A path the user gave, once it is known to be a whole GLB."""
        path = source_file(text, what, ".glb")
        with Glb(path):
            return path

    def _keep(self, model_id: str, path: Path) -> str:
        """Copy a GLB into the library under a name made from its content, and return that name."""
        folder = self._folder(model_id)
        folder.mkdir(exist_ok=True)
        draft = folder / f".new-{uuid.uuid4().hex[:8]}"
        try:
            name = f"{copy_file(path, draft)}.glb"
            if not (folder / name).is_file():
                shutil.move(draft, folder / name)
        finally:
            draft.unlink(missing_ok=True)
        return name

    def _drop_unused(self, model_id: str) -> None:
        """Delete the GLBs no prop uses. One that is being read is left for the next time."""
        used = {prop["file"] for prop in self._library.record(model_id).get("props", [])}
        for path in self._folder(model_id).glob("*.glb"):
            if KEPT_FILE.fullmatch(path.name) and path.name not in used:
                try:
                    path.unlink()
                except PermissionError:
                    continue
