"""Bring in a model from an .fbx, .obj or .blend: Blender makes its GLB, which becomes version 1."""
import shutil
import tempfile
from pathlib import Path
from typing import Any

from backend.common import WORKSPACE, ForgeError, source_file
from backend.jobs import JobRunner
from backend.library import Library
from backend.props import Props
from backend.scope_lock import SCRIPTS, job_engine
from backend.settings import Settings

SUFFIXES = (".fbx", ".obj", ".blend")
WORK_PREFIX = ".import-"


def model_file(text: str) -> Path:
    """Check the path of a file to make a model from: a GLB, or one of the kinds that Blender brings in."""
    suffix = Path(text.strip().strip('"')).suffix.lower()
    return source_file(text, "model", suffix) if suffix in SUFFIXES else source_file(text, "GLB", ".glb")


class Imports:
    """Queues the making of models from files other than a GLB."""

    def __init__(self, library: Library, settings: Settings, jobs: JobRunner, props: Props) -> None:
        """Keep the parts an import needs, and clear out what a cut-short one left."""
        self._library = library
        self._props = props
        self._settings = settings
        self._jobs = jobs
        for folder in WORKSPACE.glob(f"{WORK_PREFIX}*"):
            shutil.rmtree(folder, ignore_errors=True)

    def takes(self, source: str) -> bool:
        """Whether a path is a file this brings in, and not a GLB."""
        return Path(source.strip().strip('"')).suffix.lower() in SUFFIXES

    def start(
        self,
        name: str,
        source: str,
        events: str | None,
        checker_config: str | None,
        physics_config: str | None,
    ) -> str:
        """Queue the making of a model and return the id of the job; its result names the model.

        A file not given is looked for beside the source; "" is none.
        """
        if not name.strip():
            raise ForgeError("Give the model a name.")
        self._settings.blender()
        path = model_file(source)
        given = {"events": events, "checker_config": checker_config, "physics_config": physics_config}
        files = self._library.files_for(path, given)

        def work(jobs: JobRunner, _job_id: str) -> dict[str, Any]:
            """Make the GLB and the Blender file, and add the model."""
            with tempfile.TemporaryDirectory(prefix=WORK_PREFIX, dir=WORKSPACE, ignore_cleanup_errors=True) as folder:
                own = Path(folder)
                jobs.step("Bringing in")
                left_out = self._make(path, own)
                jobs.check_cancelled()
                blend = str(path) if path.suffix.lower() == ".blend" else None
                made = own / "model.glb", str(path), blend, files, own / "model.blend"
                model = self._library.add_made_model(name, *made, self._props.add_to_new)
            jobs.tell(model=model["id"])
            return {"model": model["id"], "left_out": left_out}

        return self._jobs.add("import", "", f"Bring in {name.strip()}", work, step=None)

    def _make(self, path: Path, own: Path) -> list[str]:
        """Open or import the file, save it, and export its GLB; return the meshes that were left out."""
        is_blend = path.suffix.lower() == ".blend"
        with job_engine(self._jobs, self._settings.blender(), path if is_blend else None) as engine:
            if not is_blend:
                engine.call("run_script", path=str(SCRIPTS / "import_model.py"), args={"path": str(path)})
            args = {"path": str(own / "model.glb"), "clips": True}
            made = engine.call("run_script", path=str(SCRIPTS / "export_model.py"), args=args, changes=False)
            engine.call("save", blend=str(own / "model.blend"))
        return made["left_out"]
