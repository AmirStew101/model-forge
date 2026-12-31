"""The balance view's side of the API: measure clips in the background and serve what was found."""
import os
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from backend.checker import THREADS, last_line
from backend.common import LOGS, ROOT, ForgeError, read_json, source_file, write_json
from backend.jobs import JobRunner
from backend.library import Library
from backend.settings import Settings

BODY_KINDS = ("full_body", "legs")
NOT_RUN: dict[str, Any] = {"ran": False}


class PhysicsRequest(BaseModel):
    """The clips to measure; those that move the whole body or the legs when none are named."""

    clips: list[str] | None = None


class Physics:
    """Queues measurements and reads their results."""

    def __init__(self, library: Library, jobs: JobRunner, settings: Settings) -> None:
        """Keep the parts a measurement needs."""
        self._library = library
        self._jobs = jobs
        self._settings = settings
        self._lock = threading.Lock()
        # The last results file read, with the date it had.
        self._read: tuple[Path, int, dict[str, Any]] | None = None

    def result(self, model_id: str, number: int, clip: str) -> dict[str, Any]:
        """What was measured on a clip, or that nothing was yet."""
        self._refuse_unknown(model_id, number, [clip])
        return self._results(self._library.version_folder(model_id, number)).get(clip, NOT_RUN)

    def start(self, model_id: str, number: int, clips: list[str] | None) -> str:
        """Queue a measurement and return the job's id."""
        self._files(model_id)
        names = clips or self._body_clips(model_id, number)
        self._refuse_unknown(model_id, number, names)
        what = ", ".join(names) if len(names) < 4 else f"{len(names)} clips"
        title = f"Measure balance of {what} of {self._library.record(model_id)['name']}, version {number}"

        def work(_jobs: JobRunner, job_id: str) -> dict[str, Any]:
            """Measure the clips when the job's turn comes."""
            report = self._measure(job_id, model_id, number, names)
            # Asked for again, because the version can have been rejected meanwhile.
            folder = self._library.version_folder(model_id, number)
            write_json(folder / "physics.json", {"clips": {**self._results(folder), **report["clips"]}})
            return {
                "clips": sorted(report["clips"]),
                "failed": report["failed"],
                "findings": sum(len(found["findings"]) for found in report["clips"].values()),
            }

        return self._jobs.add("physics", model_id, title, work)

    def _measure(self, job_id: str, model_id: str, number: int, names: list[str]) -> dict[str, Any]:
        """Run the measurement in a program of its own, which a cancel can end, and return its report."""
        folder = self._library.version_folder(model_id, number)
        log, asked, held, report_file = (
            LOGS / f"physics-{job_id}{end}" for end in (".log", "-clips.json", "-props.json", ".json"))
        write_json(asked, names)
        write_json(held, self._props(model_id, number, names))
        settings = self._settings.all()
        command = [settings["python_numpy"], "-m", "backend.physics", str(folder / "model.glb")]
        command += ["--checker-dir", settings["checker_dir"], "--clips", str(asked), "--out", str(report_file)]
        command += ["--props", str(held)]
        command += ["--fps", str(self._library.info(model_id, number)["fps"])]
        for option, path in self._files(model_id).items():
            command += [option, str(path)]
        environment = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "OPENBLAS_NUM_THREADS": THREADS,
            "OMP_NUM_THREADS": THREADS,
        }
        try:
            code = self._jobs.run_program(command, log, environment, ROOT)
            report = read_json(report_file)
        finally:
            for path in (asked, held, report_file):
                path.unlink(missing_ok=True)
        if report is None:
            raise ForgeError(f"The balance could not be measured (code {code}): {last_line(log)}")
        return report

    def _files(self, model_id: str) -> dict[str, Path]:
        """The model's configs by the option that names them; an error says which is missing."""
        source = self._library.record(model_id)["source"]
        return {
            f"--{kind}-config": source_file(source[f"{kind}_config"], f"{kind} config", ".json")
            for kind in ("checker", "physics") if source.get(f"{kind}_config")
        }

    def _props(self, model_id: str, number: int, names: list[str]) -> dict[str, Any]:
        """The model's props with the full path of each GLB, and when each clip holds them."""
        model_folder = self._library.folder(model_id)
        folder = model_folder / "props"
        return {
            "prop_weights": str(model_folder / "prop_weights.json"),
            "props": [{**prop, "glb": str(folder / prop["file"])} for prop in self._library.record(model_id).get("props", [])],
            "held": {clip["name"]: clip["props"] for clip in self._library.info(model_id, number)["clips"]
                     if clip["name"] in names and clip.get("props")},
        }

    def _body_clips(self, model_id: str, number: int) -> list[str]:
        """The clips measured when none are named; every clip but faces when none says what it moves."""
        clips = self._library.info(model_id, number)["clips"]
        names = [clip["name"] for clip in clips if clip["kind"] in BODY_KINDS]
        names = names or [clip["name"] for clip in clips if clip["kind"] != "face"]
        if not names:
            raise ForgeError("This version has no clip that moves the body.")
        return names

    def _refuse_unknown(self, model_id: str, number: int, names: list[str]) -> None:
        """Refuse a clip the version does not have."""
        known = {clip["name"] for clip in self._library.info(model_id, number)["clips"]}
        unknown = [name for name in names if name not in known]
        if unknown:
            raise ForgeError(f"Version {number} has no clip called {', '.join(unknown)}.", 404)

    def _results(self, folder: Path) -> dict[str, Any]:
        """Every clip's result of a version, read from disk again only when the file has changed."""
        path = folder / "physics.json"
        if not path.is_file():
            return {}
        with self._lock:
            changed = path.stat().st_mtime_ns
            if self._read is None or self._read[:2] != (path, changed):
                self._read = (path, changed, read_json(path)["clips"])
            return self._read[2]


def register(app: FastAPI, library: Library, jobs: JobRunner, settings: Settings) -> None:
    """Add the balance view's addresses to the app."""
    physics = Physics(library, jobs, settings)

    @app.post("/api/models/{model_id}/versions/{number}/physics")
    def start_physics(model_id: str, number: int, body: PhysicsRequest | None = None) -> dict[str, str]:
        """Queue a measurement."""
        return {"job": physics.start(model_id, number, body.clips if body else None)}

    @app.get("/api/models/{model_id}/versions/{number}/physics/{clip}")
    def get_physics(model_id: str, number: int, clip: str) -> dict[str, Any]:
        """What was measured on a clip."""
        return physics.result(model_id, number, clip)
