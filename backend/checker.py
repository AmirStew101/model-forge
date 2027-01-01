"""Run the animation checker on a version and keep the faults it finds."""
import os
import uuid
from pathlib import Path
from typing import Any

from backend.auto_checker import worked_out_config
from backend.checker_report import merge_faults
from backend.common import LOGS, WORKSPACE, ForgeError, read_json, replace_file, source_file, write_json
from backend.fault_list import FaultList
from backend.jobs import JobRunner
from backend.library import Library
from backend.limbs import has_skin
from backend.settings import DEFAULTS, Settings

THREADS = "2"
SCRIPT = "check_anims.py"
GONE = "Version {number} was taken away while it was being checked, so what was found is not kept."


class Checker:
    """Queues checks and reads their results."""

    def __init__(self, library: Library, settings: Settings, jobs: JobRunner) -> None:
        """Keep the parts a check needs."""
        self._library = library
        self._settings = settings
        self._jobs = jobs
        self._saved: dict[Path, dict[str, Any]] = {}
        # The results as the page shows them, with what the user ignores.
        self.faults = FaultList(library, self.results)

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

    def choose(self, model_id: str) -> tuple[Path, Path | None]:
        """The checker's script for a model and the config the model was given, or None; an error says which is missing.

        A model without a config is always checked by the checker that comes with the app, because another copy may not
        know the general values that a worked-out config leaves to it. Both come from one look at the model's record.
        """
        config = self._library.record(model_id)["source"]["checker_config"]
        if config:
            return self._settings.tool_folder("checker_dir") / SCRIPT, source_file(config, "checker config", ".json")
        script = Path(DEFAULTS["checker_dir"]) / SCRIPT
        if not script.is_file():
            raise ForgeError(f"The animation checker that comes with the app is not at {script}. This copy of the app is not complete.")
        return script, None

    def files(self, model_id: str, glb: Path, events: Path | None, worked_out: Path) -> tuple[Path, Path]:
        """The checker's script and the config to run it with.

        The config is the model's own, or else one worked out from a GLB of it and its events, and written at `worked_out`.
        """
        script, config = self.choose(model_id)
        if config is None:
            write_json(worked_out, worked_out_config(glb, read_json(events, {}) if events else {}))
        return script, config or worked_out

    def has_nothing_to_check(self, model_id: str, glb: Path) -> bool:
        """Whether a GLB of a model has no skin, which is all a check goes by when the model has no config."""
        return not self._library.record(model_id)["source"]["checker_config"] and not has_skin(glb)

    def start(self, model_id: str, number: int, clips: list[str] | None) -> str:
        """Queue a check of some clips, or of all of them, and return the job's id."""
        info = self._library.info(model_id, number)
        self.choose(model_id)
        if self.has_nothing_to_check(model_id, self._library.version_folder(model_id, number) / "model.glb"):
            raise ForgeError("This model has no skin, a mesh that follows bones, so there is nothing to check.")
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
            if not is_version(folder, info):
                raise ForgeError(GONE.format(number=number))
            merged = merge_faults(self.results(model_id, number), report)
            put_results(folder, merged, number)
            self._saved[folder / "check.json"] = merged
            self.faults.settle(model_id, number, list(report["clips"]))
            return {"clips": sorted(report["clips"]), "summary": report["summary"]}

        return self._jobs.add("check", model_id, title, work)

    def measure(self, job_id: str, model_id: str, glb: Path, events: Path, clips: list[str] | None) -> dict[str, Any]:
        """Run the checker on a file for the current job and return its report."""
        script, config = self.files(model_id, glb, events, LOGS / f"check-{job_id}-config.json")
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
        # One job may measure many times. A report left by an earlier run must never stand in for one that did not come.
        report_file.unlink(missing_ok=True)
        code = self._jobs.run_program(command, log, environment)
        report = read_json(report_file)
        if report is None:
            raise ForgeError(f"The checker could not finish (code {code}): {last_line(log)}")
        return report


def is_version(folder: Path, info: dict[str, Any]) -> bool:
    """Whether a folder still holds the version it held: a number is used again once its version was rejected."""
    stored = read_json(folder / "info.json", {})
    return all(stored.get(key) == info[key] for key in ("created", "sha256"))


def put_results(folder: Path, results: dict[str, Any], number: int) -> None:
    """Write a version's results in one step that fails, and makes no folder, when the version was just taken away."""
    draft = WORKSPACE / f".check-{uuid.uuid4().hex[:8]}.json"
    write_json(draft, results)
    try:
        replace_file(draft, folder / "check.json")
    except FileNotFoundError as error:
        raise ForgeError(GONE.format(number=number)) from error
    except PermissionError as error:
        raise ForgeError("Another program is holding this version's results, so what was found could not be kept. Run the checks again.") from error
    finally:
        draft.unlink(missing_ok=True)


def last_line(log: Path) -> str:
    """The last thing a program wrote, which says why it stopped."""
    lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    return lines[-1] if lines else "it wrote nothing"
