"""A model's props: things such as weapons that the page shows on its bones. They never go into a version."""
import math
import re
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from backend.common import ForgeError, new_id, source_file
from backend.glb import Glb
from backend.library import Library, copy_file, read_events
from backend.prop_events import ATTACHMENTS
from backend.prop_files import file_of, folders_of, plain_objects

IDENTITY = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
NO_BONES = "The events file names no bone that holds {thing}, so it cannot be added. Add it as a prop of your own."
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
            self._keep_list(model_id, [*self._library.record(model_id).get("props", []), prop])
        return self._shown(model_id, prop)

    def found(self, model_id: str) -> dict[str, Any]:
        """The things the events file places, each with its GLB when there is one, and the other things near the model.

        Nothing says which bone holds one of the others, so they are only offered. `more` says that a folder has more
        files than were looked at.
        """
        record = self._library.record(model_id)
        placed = self._placed(model_id)
        taken = {Path(entry["glb"]) for entry in placed if entry["glb"]}
        used = {known_file_name(prop).lower() for prop in record.get("props", [])}
        others, has_more = plain_objects(
            folders_of(record), Path(record["source"]["glb"]), lambda path: path in taken or path.name.lower() in used
        )
        beside = [{"name": path.stem, "glb": str(path)} for path in others]
        return {"placed": placed, "beside": beside, "more": has_more, "folder": record.get("props_folder")}

    def _placed(self, model_id: str) -> list[dict[str, Any]]:
        """Every thing the events file places: its GLB when one is found, its bones, and whether the model has it.

        The model has it when every bone that holds it has its prop: with one of two hands removed it can be added
        again.

        A thing that no bone holds cannot be added, so no GLB is given for it.
        """
        record = self._library.record(model_id)
        folders, model = folders_of(record), Path(record["source"]["glb"])
        there = {(prop["group"], prop["bone"]) for prop in record.get("props", [])}
        placed = []
        for thing, bones in self._places(model_id).items():
            glb = file_of(thing, folders, model) if bones else None
            path = str(glb) if glb else None
            added = bool(bones) and all((thing, bone) in there for bone in bones)
            placed.append({"thing": thing, "glb": path, "bones": list(bones), "added": added})
        return placed

    def add_found(self, model_id: str) -> list[dict[str, Any]]:
        """Make the props of every thing the events file places whose GLB is found, but for those the model has.

        One that cannot be used does not keep the others from being made; when none can, the first says why.
        """
        made, problems = [], []
        for entry in self._placed(model_id):
            if not entry["bones"] and not entry["added"]:
                problems.append(ForgeError(NO_BONES.format(thing=entry["thing"])))
            if entry["added"] or entry["glb"] is None:
                continue
            try:
                made += self.add_from_events(model_id, {entry["thing"]: entry["glb"]})
            except ForgeError as error:
                problems.append(error)
        if problems and not made:
            raise problems[0]
        return made

    def add_to_new(self, model_id: str) -> None:
        """Give a model that was just added the props that are found. Whatever is wrong with them, the model stays."""
        try:
            self.add_found(model_id)
        except Exception as error:
            print(f"The props of {model_id} could not be added: {error}", file=sys.stderr)

    def add_from_events(self, model_id: str, files: dict[str, str]) -> list[dict[str, Any]]:
        """Make a prop for every thing and bone the events file places, from one GLB for each thing.

        Only the missing ones are made: a prop that is there is left as it is, with the placing a person may have given
        it.
        """
        if not files:
            raise ForgeError("Give the GLB of at least one prop.")
        places = self._places(model_id)
        if not places:
            raise ForgeError("The current version's events file does not say where props sit.")
        unknown = [name for name in files if name not in places]
        if unknown:
            raise ForgeError(f"The events file has no prop called {', '.join(unknown)}. It has {', '.join(places)}.")
        unheld = next((name for name in files if not places[name]), None)
        if unheld is not None:
            raise ForgeError(NO_BONES.format(thing=unheld))
        self._check_bones(model_id, [bone for name in files for bone in places[name]])
        paths = {name: self._checked_glb(glb, f"GLB of {name}") for name, glb in files.items()}
        made = []
        with self._lock:
            before = self._library.record(model_id).get("props", [])
            there = {(prop["group"], prop["bone"]) for prop in before}
            for name, path in paths.items():
                kept = self._keep(model_id, path)
                for bone, matrix in places[name].items():
                    if (name, bone) not in there:
                        made.append(self._record(f"{name} {bone}", path, kept, bone, check_matrix(matrix), name))
            self._keep_list(model_id, before + made)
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
            self._keep_list(model_id, props)
        return self._shown(model_id, prop)

    def remove(self, model_id: str, prop_id: str) -> None:
        """Remove a prop, and its GLB when no other prop uses it."""
        with self._lock:
            props = self._library.record(model_id).get("props", [])
            props.remove(self._find(props, prop_id))
            self._keep_list(model_id, props)
            self._drop_unused(model_id)

    def _keep_list(self, model_id: str, props: list[dict[str, Any]]) -> None:
        """Keep a model's list of props."""
        self._library.set_props(model_id, props)

    def _places(self, model_id: str) -> dict[str, dict[str, Any]]:
        """The things the current version's events file places, each with the matrix on every bone that holds it."""
        events_file = self._library.version_folder(model_id, self._library.record(model_id)["current"]) / "events.json"
        places = read_events(events_file).get(ATTACHMENTS) if events_file.is_file() else None
        if not isinstance(places, dict):
            return {}
        return {thing: bones for thing, bones in places.items() if isinstance(bones, dict)}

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
