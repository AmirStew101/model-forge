"""The library: every model and its versions, kept under workspace/models."""
import hashlib
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from backend.clips import describe_clips
from backend.common import WORKSPACE, ForgeError, now, read_json, source_file, write_json
from backend.compare import compare_files
from backend.glb import Glb
from backend.prop_events import held_props, holding_bones

MODELS = WORKSPACE / "models"
MODEL_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
WINDOWS_NAMES = re.compile(r"con|prn|aux|nul|com\d|lpt\d")
COPY_BLOCK = 4 * 1024 * 1024
BLENDS_KEPT = 3
REJECTED_SECONDS = 7 * 24 * 3600
REJECTED_NAME = re.compile(r"\d+-(\d+)")
SOURCE_KINDS = {
    "blend": ("Blender file", ".blend"),
    "events": ("events file", ".json"),
    "checker_config": ("checker config", ".json"),
    "physics_config": ("physics config", ".json"),
}


def make_slug(name: str) -> str:
    """Turn a model's name into a folder name."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-")
    if not slug or WINDOWS_NAMES.fullmatch(slug):
        return f"model-{slug}".strip("-")
    return slug


def read_events(path: Path) -> dict[str, Any]:
    """Read an events file, checking that it describes clips."""
    try:
        events = read_json(path)
    except (ValueError, OSError) as error:
        raise ForgeError(f"The events file {path} cannot be read as JSON.") from error
    if not isinstance(events, dict) or not isinstance(events.get("clips"), dict):
        raise ForgeError(f"The events file {path} has no list of clips.")
    return events


def copy_file(source: Path, target: Path) -> str:
    """Copy a file block by block and return its SHA-256."""
    digest = hashlib.sha256()
    with source.open("rb") as reader, target.open("wb") as writer:
        while block := reader.read(COPY_BLOCK):
            digest.update(block)
            writer.write(block)
    return digest.hexdigest()


def describe_source(source: dict[str, str | None]) -> dict[str, Any]:
    """The files a model is made with, and for each that is set whether it is there; None for one that is not set."""
    files = {"physics_config": None, **source}
    return {**files, "found": {kind: Path(path).is_file() if path else None for kind, path in files.items()}}


def blend_stamp(blend: Path | None) -> list[Any] | None:
    """What tells one Blender file from another or from its later self; None when a version has none."""
    if blend is None:
        return None
    stat = blend.stat()
    return [str(blend), stat.st_size, stat.st_mtime_ns]


def add_held_props(clips: list[dict[str, Any]], events: dict[str, Any]) -> None:
    """Give each clip what its events say is held when."""
    bones = holding_bones(events)
    described = events.get("clips", {})
    for clip in clips:
        clip["props"] = held_props(described.get(clip["name"], {}), bones)


class Library:
    """Adds, lists, compares and removes models. What a version holds never changes, so it is read once."""

    def __init__(self) -> None:
        """Start with nothing read."""
        self._lock = threading.RLock()
        self._compare_lock = threading.Lock()
        self._infos: dict[tuple[str, int], dict[str, Any]] = {}
        self._comparisons: dict[tuple[str, int, int], dict[str, Any]] = {}
        self._hashes: dict[tuple[str, int, int], str] = {}

    # Folders and records ------------------------------------------------------------------------

    def folder(self, model_id: str) -> Path:
        """The folder of a model in the library; any other id is refused."""
        if not MODEL_ID.fullmatch(model_id) or not (MODELS / model_id / "model.json").is_file():
            raise ForgeError("There is no such model in the library.", 404)
        return MODELS / model_id

    def version_folder(self, model_id: str, number: int) -> Path:
        """The folder of one version of a model."""
        folder = self.folder(model_id) / "versions" / str(number)
        if number < 1 or not folder.is_dir():
            raise ForgeError(f"This model has no version {number}.", 404)
        return folder

    def record(self, model_id: str) -> dict[str, Any]:
        """What model.json says about a model."""
        return read_json(self.folder(model_id) / "model.json")

    def info(self, model_id: str, number: int) -> dict[str, Any]:
        """A version's stored details and clips."""
        key = (model_id, number)
        if key not in self._infos:
            folder = self.version_folder(model_id, number)
            info = read_json(folder / "info.json")
            events = read_json(folder / "events.json", {})
            add_held_props(info["clips"], events)
            info["bone_sets"] = events.get("bone_sets") or None
            self._infos[key] = info
        return self._infos[key]

    def version_numbers(self, model_id: str) -> list[int]:
        """The versions a model has, oldest first."""
        folders = (self.folder(model_id) / "versions").iterdir()
        return sorted(int(folder.name) for folder in folders if folder.name.isdigit())

    def models(self) -> list[dict[str, Any]]:
        """A short line about every model, last changed first."""
        lines = []
        for path in MODELS.glob("*/model.json"):
            if not MODEL_ID.fullmatch(path.parent.name):
                continue
            record = read_json(path)
            lines.append({
                "id": record["id"],
                "name": record["name"],
                "current": record["current"],
                "versions": len(self.version_numbers(record["id"])),
                "clips": len(self.info(record["id"], record["current"])["clips"]),
                "updated": record["updated"],
            })
        lines.sort(key=lambda line: line["updated"], reverse=True)
        return lines

    def model(self, model_id: str) -> dict[str, Any]:
        """A model with the list of its versions."""
        record = self.record(model_id)
        versions = []
        for number in self.version_numbers(model_id):
            info = self.info(model_id, number)
            versions.append({
                "n": number,
                **{key: info[key] for key in ("created", "label", "glb_bytes", "sha256", "from")},
                "status": "pending" if number == record.get("pending") else "accepted",
                "note": info.get("note"),
                "base": self.base_of(model_id, number),
            })
        return {
            "id": record["id"],
            "name": record["name"],
            "source": describe_source(record["source"]),
            "current": record["current"],
            "budgets": record.get("budgets", {}),
            "game": record.get("game"),
            "test_poses": record.get("test_poses"),
            "blend_behind": self.blend_behind(model_id, record["current"]),
            "versions": versions,
        }

    def pending_number(self, model_id: str) -> int | None:
        """The version that waits for a decision, or None."""
        return self.record(model_id).get("pending")

    def base_of(self, model_id: str, number: int) -> int | None:
        """The version this one was made from, or else the one before it; None for the first."""
        made_from = self.info(model_id, number).get("base")
        if made_from is not None:
            return made_from
        return number - 1 if number > 1 else None

    def blend_for(self, model_id: str, number: int) -> Path | None:
        """The Blender file that belongs with a version: its own, or the source's while its GLB is the source's."""
        own = self.version_folder(model_id, number) / "model.blend"
        if own.is_file():
            return own
        source = self.record(model_id)["source"]
        if not source["blend"] or not Path(source["blend"]).is_file() or not Path(source["glb"]).is_file():
            return None
        if self._hash(Path(source["glb"])) != self.info(model_id, number)["sha256"]:
            return None
        return Path(source["blend"])

    def checked_files(self, files: dict[str, str]) -> dict[str, str | None]:
        """The full paths of a model's files once checked; one left empty is None."""
        return {kind: self._checked_source(kind, path) for kind, path in files.items()}

    def blend_behind(self, model_id: str, number: int) -> list[str] | None:
        """What the last audit found the version's Blender file to lack; None when that file was never compared."""
        audit = read_json(self.version_folder(model_id, number) / "audit.json", {})
        if "blend_behind" not in audit or audit["blend_stamp"] != blend_stamp(self.blend_for(model_id, number)):
            return None
        return audit["blend_behind"]

    # Changes ------------------------------------------------------------------------------------

    def add_model(
        self,
        name: str,
        glb: str,
        blend: str | None,
        events: str | None,
        checker_config: str | None,
    ) -> dict[str, Any]:
        """Add a model with its GLB as version 1."""
        if not name.strip():
            raise ForgeError("Give the model a name.")
        glb_path = source_file(glb, "GLB", ".glb")
        events_path = self._events_for(glb_path, events)
        source = {
            "glb": str(glb_path),
            "blend": self._checked_source("blend", blend or ""),
            "events": str(events_path) if events_path else None,
            "checker_config": self._checked_source("checker_config", checker_config or ""),
            "physics_config": None,
        }
        return self._add(name, source, glb_path, {}, {})

    def add_made_model(
        self,
        name: str,
        glb: Path,
        source: str,
        blend: str | None,
        files: dict[str, str | None],
        model_blend: Path,
    ) -> dict[str, Any]:
        """Add a model whose GLB was made from another kind of file, keeping the Blender file that was made with it."""
        sources = {"glb": source, "blend": blend, "physics_config": None, **files}
        return self._add(name, sources, glb, {"from": source}, {"model.blend": model_blend})

    def _add(
        self,
        name: str,
        source: dict[str, str | None],
        glb: Path,
        details: dict[str, Any],
        files: dict[str, Path],
    ) -> dict[str, Any]:
        """Store version 1 and the record of a new model."""
        events = Path(source["events"]) if source["events"] else None
        with self._lock:
            model_id = self._free_id(name)
            folder = MODELS / model_id
            try:
                self._store_version(folder, 1, glb, events, "", details, files)
            except BaseException:
                shutil.rmtree(folder, ignore_errors=True)
                raise
            record = {"id": model_id, "name": name.strip(), "source": source, "current": 1, "updated": now()}
            write_json(folder / "model.json", record)
        return self.model(model_id)

    def add_version(self, model_id: str, glb: str, events: str | None, label: str) -> int:
        """Add a version from any file, leaving the current version as it is."""
        glb_path = source_file(glb, "GLB", ".glb")
        events_path = self._events_for(glb_path, events)
        with self._lock:
            self._refuse_while_pending(model_id)
            return self._append_version(model_id, glb_path, events_path, label, False)

    def refresh(self, model_id: str) -> dict[str, Any]:
        """Bring in the source GLB as the new current version when no version holds that file yet."""
        with self._lock:
            source = self.record(model_id)["source"]
            if Path(source["glb"]).suffix.lower() != ".glb":
                raise ForgeError(f"This model was made from {Path(source['glb']).name}. Bring that file in again as a new model.")
            glb_path = source_file(source["glb"], "GLB", ".glb")
            digest = self._hash(glb_path)
            known = [self.info(model_id, number)["sha256"] for number in self.version_numbers(model_id)]
            if digest in known:
                return {"changed": False}
            self._refuse_while_pending(model_id)
            events_path = source_file(source["events"], "events file", ".json") if source["events"] else None
            number = self._append_version(model_id, glb_path, events_path, "", True)
        return {"changed": True, "version": number}

    def change_model(
        self,
        model_id: str,
        current: int | None,
        name: str | None,
        files: dict[str, str],
        details: dict[str, Any],
    ) -> dict[str, Any]:
        """Rename a model, choose its current version, or change the files it is made with; "" clears one.

        `details` are other things kept on the model's record, such as its budgets, already checked.
        """
        checked = {kind: self._checked_source(kind, path) for kind, path in files.items()}
        with self._lock:
            record = self.record(model_id)
            if current is not None:
                self.version_folder(model_id, current)
                if current == record.get("pending"):
                    raise ForgeError("This version waits for a decision. Accept it to make it current.", 409)
                record["current"] = current
            if name is not None:
                if not name.strip():
                    raise ForgeError("Give the model a name.")
                record["name"] = name.strip()
            record["source"].update(checked)
            record.update(details)
            record["updated"] = now()
            write_json(self.folder(model_id) / "model.json", record)
        return self.model(model_id)

    def remove_model(self, model_id: str) -> None:
        """Take a model out of the library. The files it was made from are not touched."""
        with self._lock:
            folder = self.folder(model_id)
            leaving = MODELS / f".removed-{uuid.uuid4().hex[:8]}"
            try:
                folder.rename(leaving)
            except OSError as error:
                raise ForgeError("One of this model's files is in use. Try again in a moment.", 409) from error
            shutil.rmtree(leaving, ignore_errors=True)
            self._infos = {key: info for key, info in self._infos.items() if key[0] != model_id}
            self._comparisons = {key: found for key, found in self._comparisons.items() if key[0] != model_id}

    def rename_version(self, model_id: str, number: int, label: str) -> dict[str, Any]:
        """Change the label of a version."""
        with self._lock:
            path = self.version_folder(model_id, number) / "info.json"
            write_json(path, {**read_json(path), "label": label.strip()})
            self._infos.pop((model_id, number), None)
        return self.model(model_id)

    def set_props(self, model_id: str, props: list[dict[str, Any]]) -> None:
        """Keep a model's list of props."""
        with self._lock:
            record = self.record(model_id)
            record["props"] = props
            write_json(self.folder(model_id) / "model.json", record)

    def set_session(self, model_id: str, session: str | None, provider: str) -> None:
        """Keep the id of the model's own AI conversation, or forget it, and which AI it is with."""
        with self._lock:
            record = self.record(model_id)
            record["ai_session"] = session
            record["ai_provider"] = provider
            write_json(self.folder(model_id) / "model.json", record)

    def add_pending(
        self,
        model_id: str,
        glb: Path,
        events: Path | None,
        label: str,
        details: dict[str, Any],
        files: dict[str, Path],
    ) -> int:
        """Store the result of an edit as a version that waits for a decision. The other files are moved in."""
        with self._lock:
            self._refuse_while_pending(model_id)
            number = self.version_numbers(model_id)[-1] + 1
            self._store_version(self.folder(model_id), number, glb, events, label, details, files)
            self._set_pending(model_id, number)
            self._drop_old_blends(model_id)
        return number

    def accept_pending(self, model_id: str) -> int:
        """Make the waiting version the current one."""
        with self._lock:
            number = self.waiting_version(model_id)
            self._set_pending(model_id, None, number)
        return number

    def reject_pending(self, model_id: str) -> None:
        """Move the waiting version to the model's rejected folder, which frees its number."""
        with self._lock:
            number = self.waiting_version(model_id)
            rejected = self.folder(model_id) / "rejected"
            rejected.mkdir(exist_ok=True)
            try:
                self.version_folder(model_id, number).rename(rejected / f"{number}-{int(time.time())}")
            except OSError as error:
                raise ForgeError("One of this version's files is in use. Try again in a moment.", 409) from error
            self._set_pending(model_id, None)
            self._infos.pop((model_id, number), None)
            self._comparisons = {
                key: found for key, found in self._comparisons.items() if key[0] != model_id or number not in key[1:]
            }

    def waiting_version(self, model_id: str) -> int:
        """The version that waits for a decision; an error when there is none."""
        number = self.pending_number(model_id)
        if number is None:
            raise ForgeError("No result is waiting for a decision.", 404)
        return number

    def drop_old_rejected(self) -> None:
        """Delete rejected results after a week."""
        for folder in MODELS.glob("*/rejected/*"):
            name = REJECTED_NAME.fullmatch(folder.name)
            if name and time.time() - int(name.group(1)) > REJECTED_SECONDS:
                shutil.rmtree(folder, ignore_errors=True)

    def _set_pending(self, model_id: str, number: int | None, current: int | None = None) -> None:
        """Note which version waits for a decision and, when given, which is current."""
        record = self.record(model_id)
        record["pending"] = number
        if current is not None:
            record["current"] = current
        record["updated"] = now()
        write_json(self.folder(model_id) / "model.json", record)

    def _refuse_while_pending(self, model_id: str) -> None:
        """Refuse a new version while one waits for a decision."""
        if self.pending_number(model_id) is not None:
            raise ForgeError("A result is waiting. Accept or reject it first.", 409)

    def _drop_old_blends(self, model_id: str) -> None:
        """Keep the Blender files of only the newest versions that have one."""
        folders = [self.version_folder(model_id, number) for number in self.version_numbers(model_id)]
        blends = [folder / "model.blend" for folder in folders if (folder / "model.blend").is_file()]
        for blend in blends[:-BLENDS_KEPT]:
            blend.unlink()

    def _free_id(self, name: str) -> str:
        """A folder name for a new model that no other model has."""
        slug = make_slug(name)
        model_id, number = slug, 2
        while (MODELS / model_id).exists():
            model_id = f"{slug}-{number}"
            number += 1
        return model_id

    def _checked_source(self, kind: str, text: str) -> str | None:
        """The full path of one of a model's files once checked, or None when it is left empty."""
        if not text.strip():
            return None
        path = source_file(text, *SOURCE_KINDS[kind])
        if kind == "events":
            read_events(path)
        return str(path)

    def _events_for(self, glb: Path, events: str | None) -> Path | None:
        """The events file named, or else events.json beside the GLB when there is one."""
        if events:
            return source_file(events, "events file", ".json")
        beside = glb.with_name("events.json")
        return beside if beside.is_file() else None

    def _append_version(self, model_id: str, glb: Path, events: Path | None, label: str, make_current: bool) -> int:
        """Store the next version and note the change on the model."""
        record = self.record(model_id)
        number = self.version_numbers(model_id)[-1] + 1
        self._store_version(self.folder(model_id), number, glb, events, label)
        if make_current:
            record["current"] = number
        record["updated"] = now()
        write_json(self.folder(model_id) / "model.json", record)
        return number

    def _store_version(
        self,
        model_folder: Path,
        number: int,
        glb: Path,
        events: Path | None,
        label: str,
        details: dict[str, Any] | None = None,
        files: dict[str, Path] | None = None,
    ) -> None:
        """Copy the files in and describe them; the version appears only once it is complete."""
        draft = model_folder / "versions" / f".new-{uuid.uuid4().hex[:8]}"
        draft.mkdir(parents=True)
        try:
            described: dict[str, Any] = {}
            if events:
                described = read_events(events)
                shutil.copyfile(events, draft / "events.json")
            digest = copy_file(glb, draft / "model.glb")
            with Glb(draft / "model.glb") as opened:
                clips = describe_clips(opened, described)
            info = {
                "created": now(),
                "label": label.strip(),
                "glb_bytes": (draft / "model.glb").stat().st_size,
                "sha256": digest,
                "from": str(glb),
                **(details or {}),
                **clips,
            }
            for name, path in (files or {}).items():
                shutil.move(path, draft / name)
            write_json(draft / "info.json", info)
            draft.rename(model_folder / "versions" / str(number))
        except BaseException:
            shutil.rmtree(draft, ignore_errors=True)
            raise

    def _hash(self, path: Path) -> str:
        """The SHA-256 of a file, worked out again only when its size or date has changed."""
        stat = path.stat()
        key = (str(path), stat.st_size, stat.st_mtime_ns)
        if key not in self._hashes:
            with path.open("rb") as reader:
                self._hashes[key] = hashlib.file_digest(reader, "sha256").hexdigest()
        return self._hashes[key]

    # Comparison ---------------------------------------------------------------------------------

    def comparison(self, model_id: str, newer: int, older: int) -> dict[str, Any]:
        """Compare two versions, or return the comparison already made."""
        newer_folder = self.version_folder(model_id, newer)
        older_folder = self.version_folder(model_id, older)
        with self._compare_lock:
            found = self.saved_comparison(model_id, newer, older)
            if found is None:
                found = compare_files(older_folder / "model.glb", newer_folder / "model.glb")
                write_json(newer_folder / f"compare_{older}.json", found)
                self._comparisons[(model_id, newer, older)] = found
        return found

    def saved_comparison(self, model_id: str, newer: int, older: int) -> dict[str, Any] | None:
        """A comparison made before, or None."""
        key = (model_id, newer, older)
        if key not in self._comparisons:
            found = read_json(self.version_folder(model_id, newer) / f"compare_{older}.json")
            if found is None:
                return None
            self._comparisons[key] = found
        return self._comparisons[key]
