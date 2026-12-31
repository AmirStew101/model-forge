"""The file the worker has open: opening, importing, saving, scripts, and putting things back after a failure."""

import json
import os
import sys
import tempfile
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import bpy

from engine.registry import CommandError, command, number

# First bytes of a .blend: plain, gzip compressed and zstd compressed.
BLEND_STARTS: tuple[bytes, ...] = (b"BLENDER", b"\x1f\x8b", b"\x28\xb5\x2f\xfd")


@dataclass
class Session:
    """What the worker knows about the data it holds."""

    # The Blender file last opened. Saving never replaces it unless overwrite is given. None after a GLB import.
    opened: Path | None = None
    # The Blender file the data was last read from or saved to, None when it has never been in one.
    file: Path | None = None
    # The GLB the data was imported from, None when it came from a Blender file.
    imported: Path | None = None
    # Whether the data has changed since `file` was read or written.
    unsaved: bool = False
    # Size and modification time of `file` at that moment, to notice another program replacing it.
    stamp: tuple[int, int] | None = None


SESSION = Session()


def file_stamp(path: Path) -> tuple[int, int]:
    """Return the size and modification time that identify the contents of a file."""
    info = path.stat()
    return info.st_size, info.st_mtime_ns


def existing_file(value: Any, label: str) -> Path:
    """Return the absolute path of a file that must exist."""
    path = Path(str(value)).absolute()
    if not path.is_file():
        raise CommandError(f"The {label} does not exist: {path}")
    return path


def output_file(value: Any, suffix: str) -> Path:
    """Return the absolute path of a file to write, creating its folder. The name must end in `suffix`."""
    path = Path(str(value)).absolute()
    if path.suffix.lower() != suffix:
        raise CommandError(f"The path must end in {suffix}: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def same_file(first: Path | None, second: Path | None) -> bool:
    """Tell whether two paths name one file, whatever their spelling."""
    if first is None or second is None:
        return False
    if first.exists() and second.exists():
        return os.path.samefile(first, second)
    return os.path.normcase(first) == os.path.normcase(second)


def note_opened(path: Path) -> None:
    """Record that the data now comes from the Blender file `path`."""
    SESSION.opened = SESSION.file = path
    SESSION.imported = None
    SESSION.unsaved = False
    SESSION.stamp = file_stamp(path)


def start_session() -> None:
    """Set the preferences the worker relies on and note a file given on Blender's command line."""
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    if bpy.data.filepath:
        note_opened(Path(bpy.data.filepath))


def load_blend(path: Path) -> None:
    """Read a Blender file in place of the current data, with scripts stored inside it switched off."""
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)


def take_snapshot(folder: str) -> Path:
    """Return a Blender file that holds the current data: the open file when it still does, else a temporary copy."""
    if SESSION.file and not SESSION.unsaved and SESSION.file.is_file() and file_stamp(SESSION.file) == SESSION.stamp:
        return SESSION.file
    path = Path(folder) / "before.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, compress=False)
    return path


@contextmanager
def restored_on_failure() -> Iterator[None]:
    """Reload the data as it was when the body fails. For commands that can change anything in the file."""
    before = Session(**vars(SESSION))
    with tempfile.TemporaryDirectory(prefix="model_forge_") as folder:
        snapshot = take_snapshot(folder)
        try:
            yield
        except BaseException:
            load_blend(snapshot)
            vars(SESSION).update(vars(before))
            raise


def counts() -> dict[str, Any]:
    """Return the names of the armatures and the number of actions, the answer to opening a file."""
    return {"armatures": armature_names(), "actions": len(bpy.data.actions)}


def armature_names() -> list[str]:
    """Return the names of the armature objects in the file."""
    return [item.name for item in bpy.data.objects if item.type == "ARMATURE"]


def find_armature(name: str | None = None) -> bpy.types.Object:
    """Return the armature object called `name`, or the only one in the file when no name is given."""
    names = armature_names()
    if name is None and len(names) == 1:
        name = names[0]
    if name is None and not names:
        raise CommandError("The file has no armature.")
    if name is None:
        raise CommandError(f"The file has several armatures, so name one: {', '.join(names)}.")
    if name not in names:
        raise CommandError(f"There is no armature named {name}.")
    return bpy.data.objects[name]


@command("open")
def open_blend(blend: str) -> dict[str, Any]:
    """Open a Blender file in place of the current data. Unsaved changes are dropped."""
    path = existing_file(blend, "Blender file")
    with path.open("rb") as stream:
        start = stream.read(8)
    if not start.startswith(BLEND_STARTS):
        raise CommandError(f"This is not a Blender file: {path}")
    with restored_on_failure():
        load_blend(path)
        note_opened(path)
    return {"file": str(path), **counts()}


@command("import_glb")
def import_glb(glb: str, fps: int = 24) -> dict[str, Any]:
    """Start a clean scene from a GLB. A GLB stores seconds, so `fps` decides which frames its keys land on."""
    path = existing_file(glb, "GLB")
    rate = int(number(fps, "fps"))
    if rate < 1:
        raise CommandError("fps must be at least 1.")
    with path.open("rb") as stream:
        if stream.read(4) != b"glTF":
            raise CommandError(f"This is not a GLB: {path}")
    with restored_on_failure():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        start_session()
        bpy.context.scene.render.fps = rate
        bpy.context.scene.frame_start = 0
        bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
        for action in bpy.data.actions:
            action.use_fake_user = True
        vars(SESSION).update(vars(Session(imported=path, unsaved=True)))
    return {"glb": str(path), "fps": rate, **counts()}


@command("save")
def save(blend: str, overwrite: bool = False) -> dict[str, Any]:
    """Save the data as a Blender file, which becomes the current file. The file that was opened is kept as it was."""
    path = output_file(blend, ".blend")
    if same_file(path, SESSION.opened) and overwrite is not True:
        raise CommandError("This is the file that was opened. Save under another name, or pass overwrite true.")
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    SESSION.file = path
    SESSION.unsaved = False
    SESSION.stamp = file_stamp(path)
    return {"file": str(path), "bytes": SESSION.stamp[0]}


@command("state")
def state() -> dict[str, Any]:
    """Tell which file is open, its armatures with their current actions, and whether there are unsaved changes."""
    current: dict[str, str | None] = {}
    for name in armature_names():
        animation = bpy.data.objects[name].animation_data
        current[name] = animation.action.name if animation and animation.action else None
    return {
        "file": str(SESSION.file) if SESSION.file else None,
        "opened": str(SESSION.opened) if SESSION.opened else None,
        "imported": str(SESSION.imported) if SESSION.imported else None,
        "armatures": list(current),
        "current_action": next(iter(current.values()), None),
        "current_actions": current,
        "frame": bpy.context.scene.frame_current,
        "unsaved": SESSION.unsaved,
        "blender": bpy.app.version_string,
    }


def execute_script(path: Path, args: Any) -> Any:
    """Run a Python file as a main program with ARGS set and return its RESULT, checked to fit in an answer."""
    names = {"__name__": "__main__", "__file__": str(path), "ARGS": args, "RESULT": None}
    search_path = list(sys.path)
    sys.path.insert(0, str(path.parent))
    try:
        exec(compile(path.read_text("utf-8-sig"), str(path), "exec"), names)
        return json.loads(json.dumps(names["RESULT"], allow_nan=False))
    finally:
        sys.path[:] = search_path


@command("run_script")
def run_script(path: str, args: Any = None, changes: bool = True) -> Any:
    """Run a Python file in the session and return its RESULT. When it fails, everything it changed is put back.

    Pass `changes` false for a check that only reads, so that the data is not marked as unsaved.
    """
    script = existing_file(path, "script")
    opened_before = bpy.data.filepath
    with restored_on_failure():
        try:
            result = execute_script(script, {} if args is None else args)
        except (Exception, SystemExit) as error:
            traceback.print_exc()
            raise CommandError(f"The script {script.name} failed: {type(error).__name__}: {error}") from error
    if bpy.data.filepath and bpy.data.filepath != opened_before:
        note_opened(Path(bpy.data.filepath))
    SESSION.unsaved = SESSION.unsaved or changes is not False
    return result
