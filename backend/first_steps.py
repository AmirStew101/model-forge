"""The Setup panel's side of the API: the checks, the sample model, and whether the panel was closed."""
import threading
from typing import Any

from backend.common import ROOT, WORKSPACE, ForgeError, read_json, write_json
from backend.library import Library
from backend.props import Props
from backend.settings import Settings
from backend.setup_checks import make_shortcut, missing_ids, run_checks

RECORD = WORKSPACE / "setup.json"
SAMPLES = ROOT / "samples"
SAMPLE_NAME = "Sample character"
SAMPLE_FILES = {
    "glb": "sample.glb", "blend": "sample.blend", "events": "sample_events.json",
    "checker_config": "sample_checker.json", "physics_config": "sample_physics.json",
}
SAMPLE_PROPS = {"hammer": "hammer.glb"}


class FirstSteps:
    """Answers the Setup panel and does what its buttons ask."""

    def __init__(self, library: Library, props: Props, settings: Settings) -> None:
        """Keep the parts it works with."""
        self._library = library
        self._props = props
        self._settings = settings
        self._lock = threading.Lock()

    def state(self) -> dict[str, Any]:
        """Every check, how many essential things are missing, and whether to show the panel by itself.

        It shows on a first run, which starts with an empty library and lasts until the panel is closed. After that it
        shows only when something essential is missing that was there when it was last closed.
        """
        self._settings.look_again()
        checks = run_checks(self._settings)
        missing = missing_ids(checks)
        with self._lock:
            record = read_json(RECORD, {})
            if not record.get("started") and not self._library.models():
                record["started"] = True
                write_json(RECORD, record)
        first_run = record.get("started", False) and "known_missing" not in record
        is_new = bool(set(missing) - set(record.get("known_missing", [])))
        return {
            "ready": not missing,
            "needed": len(missing),
            "first_run": first_run,
            "show": first_run or is_new,
            "checks": checks,
            "sample": self._sample(record),
        }

    def add_sample(self) -> dict[str, Any]:
        """Add the sample model, or answer with it when it is there already."""
        with self._lock:
            record = read_json(RECORD, {})
            sample = self._sample(record)
            if sample["added"]:
                return self._library.model(sample["model"])
            if not sample["available"]:
                raise ForgeError("The sample's files are not in the samples folder of this copy of the app.", 404)
            files = {kind: str(SAMPLES / name) for kind, name in SAMPLE_FILES.items()}
            physics = files.pop("physics_config")
            model = self._library.add_model(SAMPLE_NAME, **files)
            self._library.change_model(model["id"], None, None, {"physics_config": physics}, {})
            self._props.add_from_events(model["id"], {name: str(SAMPLES / file) for name, file in SAMPLE_PROPS.items()})
            write_json(RECORD, {**record, "sample": model["id"]})
        return self._library.model(model["id"])

    def add_shortcut(self) -> str:
        """Make the Desktop shortcut and return its name."""
        try:
            return make_shortcut()
        except ForgeError as error:
            raise ForgeError(f"{error.message} Model Forge.exe in the app's folder starts it too.") from error

    def dismiss(self) -> None:
        """Remember that the panel was closed, and what was missing then, so that it does not come back for that."""
        missing = missing_ids(run_checks(self._settings))
        with self._lock:
            write_json(RECORD, {**read_json(RECORD, {}), "known_missing": missing})

    def _sample(self, record: dict[str, Any]) -> dict[str, Any]:
        """Whether the sample can be added, and which model it is when it was."""
        names = [*SAMPLE_FILES.values(), *SAMPLE_PROPS.values()]
        known = {model["id"] for model in self._library.models()}
        model = record.get("sample") if record.get("sample") in known else None
        return {"available": all((SAMPLES / name).is_file() for name in names), "added": model is not None, "model": model}
