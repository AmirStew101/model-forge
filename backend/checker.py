"""Run the animation checker on a version and keep the faults it finds."""
import os
from pathlib import Path
from typing import Any

from backend.common import LOGS, ForgeError, now, read_json, source_file, write_json
from backend.jobs import JobRunner
from backend.library import Library
from backend.settings import Settings

THREADS = "2"


class Checker:
    """Queues checks and reads their results."""

    def __init__(self, library: Library, settings: Settings, jobs: JobRunner) -> None:
        """Keep the parts a check needs."""
        self._library = library
        self._settings = settings
        self._jobs = jobs
        self._saved: dict[Path, dict[str, Any]] = {}

    def results(self, model_id: str, number: int) -> dict[str, Any]:
        """What the checks of a version have found so far."""
        path = self._library.version_folder(model_id, number) / "check.json"
        saved = self._saved.get(path)
        if saved is None or not path.is_file():
            saved = read_json(path, {"ran": False, "clips": {}, "accepted": {}})
            self._saved[path] = saved
        return saved

    def forget(self, model_id: str, number: int) -> None:
        """Forget what was read about a version that is being taken away."""
        self._saved.pop(self._library.version_folder(model_id, number) / "check.json", None)

    def files(self, model_id: str) -> tuple[Path, Path]:
        """The checker's script and the model's config; an error says which is missing."""
        config = self._library.record(model_id)["source"]["checker_config"]
        if not config:
            raise ForgeError("A checker config is needed to check this model. It has none.")
        config_path = source_file(config, "checker config", ".json")
        script = Path(self._settings.all()["checker_dir"]) / "check_anims.py"
        if not script.is_file():
            raise ForgeError(f"The animation checker is not at {script}. Change its folder in the settings.")
        return script, config_path

    def start(self, model_id: str, number: int, clips: list[str] | None) -> str:
        """Queue a check of some clips, or of all of them, and return the job's id."""
        info = self._library.info(model_id, number)
        self.files(model_id)
        known = [clip["name"] for clip in info["clips"]]
        unknown = [name for name in clips or [] if name not in known]
        if unknown:
            raise ForgeError(f"Version {number} has no clip called {', '.join(unknown)}.")
        names = clips or known
        what = "all clips" if len(names) == len(known) else ", ".join(names) if len(names) < 4 else f"{len(names)} clips"
        title = f"Check {what} of {self._library.record(model_id)['name']}, version {number}"

        def work(_jobs: JobRunner, job_id: str) -> dict[str, Any]:
            """Check the clips when the job's turn comes."""
            folder = self._library.version_folder(model_id, number)
            report = self.measure(job_id, model_id, folder / "model.glb", folder / "events.json", clips)
            merged = merge_faults(self.results(model_id, number), report)
            write_json(folder / "check.json", merged)
            self._saved[folder / "check.json"] = merged
            return {"clips": sorted(report["clips"]), "summary": report["summary"]}

        return self._jobs.add("check", model_id, title, work)

    def measure(self, job_id: str, model_id: str, glb: Path, events: Path, clips: list[str] | None) -> dict[str, Any]:
        """Run the checker on a file for the current job and return its report."""
        script, config = self.files(model_id)
        log = LOGS / f"check-{job_id}.log"
        report_file = LOGS / f"check-{job_id}.json"
        command = [self._settings.all()["python_numpy"], str(script), str(glb)]
        command += ["--config", str(config), "--json", str(report_file), "--jobs", "1"]
        if events.is_file():
            command += ["--events", str(events)]
        if clips:
            command += ["--clips", ",".join(clips)]
        environment = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "OPENBLAS_NUM_THREADS": THREADS,
            "OMP_NUM_THREADS": THREADS,
        }
        code = self._jobs.run_program(command, log, environment)
        report = read_json(report_file)
        if report is None:
            raise ForgeError(f"The checker could not finish (code {code}): {last_line(log)}")
        return report


def merge_faults(earlier: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """The checker's new results over the earlier ones of the same clips, in the app's form."""
    found = {name: read_faults(clip, False) for name, clip in report["clips"].items()}
    accepted = {name: read_faults(clip, True) for name, clip in report["clips"].items()}
    return {
        "ran": True,
        "checked": now(),
        "clips": {**earlier["clips"], **found},
        "accepted": {name: faults for name, faults in {**earlier["accepted"], **accepted}.items() if faults},
    }


def read_faults(clip: dict[str, Any], accepted: bool) -> list[dict[str, Any]]:
    """A clip's faults in the app's form: either those still open or those on the checker's allow list."""
    faults = []
    for fault in clip["faults"]:
        if ("allowed" in fault) != accepted:
            continue
        entry = {"check": fault["check"], "frames": fault["span"], "text": fault["text"]}
        for key in ("value", "limit"):
            if fault[key] is not None:
                entry[key] = fault[key]
        if accepted:
            entry["reason"] = fault["allowed"]
        faults.append(entry)
    return faults


def last_line(log: Path) -> str:
    """The last thing a program wrote, which says why it stopped."""
    lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    return lines[-1] if lines else "it wrote nothing"
