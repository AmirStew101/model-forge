"""Folders, errors and JSON files shared by every part of the back end."""
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
# The two folders the app writes in. The self-test sets these to temporary ones.
WORKSPACE = Path(os.environ.get("MODEL_FORGE_WORKSPACE") or ROOT / "workspace")
LOGS = Path(os.environ.get("MODEL_FORGE_LOGS") or ROOT / "logs")
NAMES_IN_TEXT = 6
# The app's version, from the one file that holds it. The launcher and the name of a packed copy take it from there too.
APP_VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()


class ForgeError(Exception):
    """A problem to show to the user in one plain sentence, with its HTTP status and what else the answer carries."""

    def __init__(self, message: str, status: int = 400, **details: Any) -> None:
        """Keep the sentence, the status and the details."""
        super().__init__(message)
        self.message = message
        self.status = status
        self.details = details


def named(names: list[str]) -> str:
    """A few names, and how many more there are."""
    shown = ", ".join(names[:NAMES_IN_TEXT])
    return shown if len(names) <= NAMES_IN_TEXT else f"{shown} and {len(names) - NAMES_IN_TEXT} more"


def now() -> str:
    """The current time in UTC, as text."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def new_id() -> str:
    """A short random id for a note or a job."""
    return uuid.uuid4().hex[:10]


def read_json(path: Path, default: Any = None) -> Any:
    """Read a JSON file, or return the default when there is no such file."""
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    """Write a JSON file in one step, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    draft.write_text(json.dumps(value, indent=1), encoding="utf-8")
    os.replace(draft, path)


def source_file(text: str, what: str, suffix: str) -> Path:
    """Check a path the user typed: absolute, existing and of the right kind."""
    path = Path(text.strip().strip('"'))
    if not path.is_absolute():
        raise ForgeError(f"Give the full path of the {what}, starting with the drive.")
    if path.suffix.lower() != suffix:
        raise ForgeError(f"The {what} must be a {suffix} file: {path}")
    if not path.is_file():
        raise ForgeError(f"There is no {what} at {path}")
    return path
