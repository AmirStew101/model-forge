"""What the two kinds of edit, a note for the AI and a retime by hand, have in common."""
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.checker import Checker
from backend.common import ForgeError
from backend.glb import Glb
from backend.jobs import JobRunner
from backend.library import Library
from backend.notes import Notes
from backend.settings import Settings


@dataclass
class Parts:
    """The parts of the back end an edit works with."""

    library: Library
    notes: Notes
    settings: Settings
    jobs: JobRunner
    checker: Checker


class ClipEdit:
    """One edit of one clip of a model's current version. A kind of edit fills in how the result is made.

    Everything else, from the checks to the version that waits for a decision, is the same for every kind.
    """

    # The kind and the title of its job, the label of its version, and what its job's record carries besides.
    kind = ""
    title = ""
    label = ""
    # Whether making it starts Blender.
    needs_blender = True
    job_details: dict[str, Any] = {}

    def __init__(self, parts: Parts, model_id: str, clip: str | None) -> None:
        """Look at the current version and refuse a clip it does not have. None is an edit of the model itself."""
        self.parts = parts
        self.model_id = model_id
        self.clip = clip
        self.record = parts.library.record(model_id)
        self.number: int = self.record["current"]
        self.info = parts.library.info(model_id, self.number)
        self.folder = parts.library.version_folder(model_id, self.number)
        if clip is not None and clip not in [entry["name"] for entry in self.info["clips"]]:
            raise ForgeError(f"The current version has no clip called {clip}.")

    @property
    def glb(self) -> Path:
        """The current version's GLB."""
        return self.folder / "model.glb"

    @property
    def events(self) -> Path | None:
        """The current version's events file, when it has one."""
        path = self.folder / "events.json"
        return path if path.is_file() else None

    @property
    def blender(self) -> str:
        """Blender's path."""
        return self.parts.settings.blender()

    def queued(self) -> None:
        """Called when the job is about to be queued."""

    def dropped(self, result: str) -> None:
        """Called when the job ended without a result: `result` is "failed" or "cancelled"."""

    def make(self, job_id: str, own: Path) -> dict[str, Any]:
        """Write the result's files into `own` and return what its version records.

        The files are `model.glb`, `model.blend` and, when the version has one, `events.json`; a `report.md` is kept
        too. The record holds at least `note`, `put_back` and `remarks`.
        """
        raise NotImplementedError

    def deliver(self, own: Path) -> list[str]:
        """Write the result's `model.glb` and `events.json` without Blender and return the remarks. Only an edit by hand can.

        A fix is tried out with this before it is offered, so what it was measured on is what the edit then makes.
        """
        raise NotImplementedError

    def own_blend(self, own: Path) -> Path | None:
        """Copy the current version's Blender file to where nothing else writes; None when it has none."""
        blend = self.parts.library.blend_for(self.model_id, self.number)
        if blend is None:
            return None
        shutil.copyfile(blend, own / "base.blend")
        return own / "base.blend"

    def clip_end(self, glb: Path) -> float:
        """When the clip ends in a GLB, in seconds."""
        with Glb(glb) as opened:
            return next(animation.duration for animation in opened.animations if animation.name == self.clip)
