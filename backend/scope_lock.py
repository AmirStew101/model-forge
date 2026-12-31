"""The Blender steps around an AI job: making its working file, and taking only the note's clip out of its result."""
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from backend.common import ForgeError
from backend.glb import Glb
from backend.glb_splice import BONE_PATHS, Track, splice
from backend.glb_model import mesh_nodes
from backend.jobs import JobRunner
from backend.privacy import private_texts
from engine.client import Engine, EngineError

SCRIPTS = Path(__file__).with_name("blender")
CALL_SECONDS = 1200
BEFORE = "model_forge_before"
# How far apart two exports of the same thing may be.
TOLERANCE = 1e-5
ON_FRAME = 0.02

Keys = tuple[np.ndarray, np.ndarray]


class JobEngine(Engine):
    """An engine that a cancelled job can end from another thread."""

    def end(self) -> None:
        """End Blender at once; the call that was waiting for it fails."""
        process: subprocess.Popen[bytes] | None = self._process
        if process is not None:
            process.kill()


@contextmanager
def job_engine(jobs: JobRunner, blender: str, blend: Path | None) -> Iterator[Engine]:
    """Run one Blender for the current job and close it at the end."""
    engine = JobEngine(blend=blend, blender=blender, call_timeout=CALL_SECONDS)
    try:
        with jobs.ended_by(engine.end), engine:
            yield engine
    except EngineError as error:
        raise ForgeError(f"Blender could not finish: {error}") from error


def make_work_file(
    jobs: JobRunner,
    blender: str,
    blend: Path | None,
    glb: Path,
    fps: float,
    work: Path,
    hide_name: bool,
) -> None:
    """Save the current version as the AI's working file; `hide_name` takes out the folders of this PC's user."""
    def clean(engine: Engine) -> None:
        """Take the private folders out of the open file."""
        if hide_name:
            engine.call("run_script", path=str(SCRIPTS / "clean_names.py"), args={"names": private_texts()})

    change_blend(jobs, blender, blend, glb, fps, work, clean)


def retime_blend(
    jobs: JobRunner,
    blender: str,
    base: Path | None,
    glb: Path,
    fps: float,
    result: Path,
    clip: str,
    anchors: list[list[int]],
) -> None:
    """Save the current version's Blender file with one clip's keys moved through the anchors."""
    def retime(engine: Engine) -> None:
        """Key the anchors, so that the motion between keys follows them too, and move the keys."""
        frames = [old for old, _new in anchors]
        engine.call("run_script", path=str(SCRIPTS / "retime_exactly.py"), args={"action": clip, "frames": frames})
        engine.call("retime", action=clip, anchors=anchors)

    change_blend(jobs, blender, base, glb, fps, result, retime)


def import_glb(engine: Engine, glb: Path, fps: float) -> None:
    """Open a version that has no Blender file from its GLB, with its meshes under the GLB's names."""
    engine.call("import_glb", glb=str(glb), fps=round(fps))
    engine.call("run_script", path=str(SCRIPTS / "name_meshes.py"), args={"names": mesh_nodes(glb)})


def change_blend(
    jobs: JobRunner,
    blender: str,
    base: Path | None,
    glb: Path,
    fps: float,
    result: Path,
    change: Callable[[Engine], None],
) -> None:
    """Open the current version's Blender file, or its GLB when it has none, change it and save it as the result."""
    with job_engine(jobs, blender, base) as engine:
        if base is None:
            import_glb(engine, glb, fps)
        change(engine)
        engine.call("save", blend=str(result))


def pose_blend(
    jobs: JobRunner,
    blender: str,
    base: Path | None,
    glb: Path,
    fps: float,
    result: Path,
    pose: dict[str, Any],
) -> None:
    """Save the current version's Blender file with some bones of one clip changed by the pose rule."""
    def change(engine: Engine) -> None:
        """Change the clip's curves."""
        engine.call("run_script", path=str(SCRIPTS / "pose_bones.py"), args=pose)

    change_blend(jobs, blender, base, glb, fps, result, change)


def take_clip(
    jobs: JobRunner,
    blender: str,
    base: Path,
    result: Path,
    clip: str,
    bones: list[str],
    samples: int,
    folder: Path,
) -> dict[str, list[str]]:
    """Bring the note's clip from the AI's file into the current version's Blender file.

    Writes `before.glb` and `after.glb`, the clip exported from each, and `model.blend`. Returns the actions the AI
    changed, added and removed in its own file.
    """
    export = {"actions": [clip], "trim_to_keyed": False, "samples_per_frame": samples}
    with job_engine(jobs, blender, base) as engine:
        differences = engine.call(
            "run_script", path=str(SCRIPTS / "compare_actions.py"), args={"other": str(result)}, changes=False
        )
        if clip not in differences["changed"]:
            return differences
        engine.call("export_glb", path=str(folder / "before.glb"), **export)
        if bones:
            engine.call("copy_action", source=clip, name=BEFORE)
        engine.call("replace_actions_from", blend=str(result), actions=[clip])
        if bones:
            names = {"action": clip, "before": BEFORE, "bones": bones}
            engine.call("run_script", path=str(SCRIPTS / "keep_bones.py"), args=names)
            engine.call("delete_action", name=BEFORE)
        engine.call("export_glb", path=str(folder / "after.glb"), **export)
        engine.call("save", blend=str(folder / "model.blend"))
    return differences


def clip_tracks(glb: Glb, clip: str) -> dict[Track, tuple[int, int]]:
    """The bone tracks of a clip, with the numbers of their keys in the file."""
    for animation in glb.animations:
        if animation.name == clip:
            return {(item.node, item.path): (item.times, item.values) for item in animation.channels if item.path in BONE_PATHS}
    raise ForgeError(f"{glb.path.name} has no clip called {clip}.")


def samples_needed(path: Path, clip: str, fps: float) -> int:
    """How many keys a frame to export: 1 when every key of the clip is on a whole frame, else 4, the engine's finest."""
    with Glb(path) as glb:
        numbers = {times for times, _values in clip_tracks(glb, clip).values()}
        frames = np.unique(np.concatenate([glb.read(number).ravel() for number in numbers] or [np.zeros(1)])) * fps
    return 1 if (np.abs(frames - np.round(frames)) < ON_FRAME).all() else 4


def put_clip(current: Path, folder: Path, clip: str, out: Path) -> tuple[int, list[str]]:
    """Write the current GLB with the tracks the AI changed in the clip; return how many, and what to tell the user.

    A track is taken when the clip's export differs from the export of the clip as it was. The others stay as they
    were delivered, and a bone the clip never moved is added only when it now moves.
    """
    with Glb(current) as base, Glb(folder / "before.glb") as before, Glb(folder / "after.glb") as after:
        present = clip_tracks(base, clip)
        old, new = clip_tracks(before, clip), clip_tracks(after, clip)
        wanted = set()
        for track, numbers in new.items():
            keys = (after.read(numbers[0]), after.read(numbers[1]))
            was = (before.read(old[track][0]), before.read(old[track][1])) if track in old else None
            if was is None or differs(was, keys, track[1]):
                if track in present or was is None or not same_stillness(was, keys):
                    wanted.add(track)
    lengths = splice(current, folder / "after.glb", [clip], out, {clip: wanted})
    return len(wanted), [length_remark(*lengths[clip])] if clip in lengths else []


def length_remark(before: float, after: float, has_shapes: bool) -> str:
    """Say that a clip's length changed, and what that did to its shape tracks."""
    text = f"The clip went from {before:.2f} s to {after:.2f} s"
    if has_shapes:
        return f"{text}; its shape tracks were stretched to match and were not re-animated."
    return f"{text}."


def differs(first: Keys, second: Keys, path: str) -> bool:
    """Whether two tracks have other keys; a turn and its negative are the same turn."""
    if first[0].shape != second[0].shape or first[1].shape != second[1].shape:
        return True
    if np.abs(first[0] - second[0]).max(initial=0) > TOLERANCE:
        return True
    gap = np.abs(first[1] - second[1]).max(axis=1)
    if path == "rotation":
        gap = np.minimum(gap, np.abs(first[1] + second[1]).max(axis=1))
    return bool(gap.max(initial=0) > TOLERANCE)


def same_stillness(first: Keys, second: Keys) -> bool:
    """Whether two tracks both stand still in the same place, however long they are."""
    values = np.concatenate([first[1], second[1]])
    return bool(np.ptp(values, axis=0).max(initial=0) <= TOLERANCE)
