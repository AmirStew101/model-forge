"""Folders, errors and JSON files shared by every part of the back end."""
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
# The two folders the app writes in. The self-test sets these to temporary ones.
WORKSPACE = Path(os.environ.get("MODEL_FORGE_WORKSPACE") or ROOT / "workspace")
LOGS = Path(os.environ.get("MODEL_FORGE_LOGS") or ROOT / "logs")
NAMES_IN_TEXT = 6
# How often, and how long apart, a file that someone else has at that instant is tried again.
BUSY_TRIES = 40
BUSY_SECONDS = 0.025
# One of these is held while a file is read or put in place, so that the app's own readers and writers never meet on
# one. Which of them is told by the file's path, so that a file someone else holds does not keep the others waiting.
FILE_LOCKS = [threading.Lock() for _ in range(64)]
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


def file_lock(path: Path) -> threading.Lock:
    """The lock of a file. Two files seldom share one, and it only costs them a moment when they do."""
    return FILE_LOCKS[hash(os.path.normcase(os.path.abspath(path))) % len(FILE_LOCKS)]


def waited_out(path: Path, action: Callable[[], Any]) -> Any:
    """Read or replace a file, trying again for a moment while Windows says that someone else has it.

    A file that is being read cannot be replaced at that instant, and one that is being replaced cannot be read. The
    file's lock is held for each try only, not for the wait between two, so others are never kept waiting by a file
    that another program holds.
    """
    for tries_left in range(BUSY_TRIES - 1, -1, -1):
        try:
            with file_lock(path):
                return action()
        except PermissionError:
            if tries_left == 0:
                raise
            time.sleep(BUSY_SECONDS)
    return None


def read_json(path: Path, default: Any = None) -> Any:
    """Read a JSON file, or return the default when there is no such file."""
    if not path.is_file():
        return default
    return json.loads(waited_out(path, lambda: path.read_text(encoding="utf-8-sig")))


def replace_file(draft: Path, path: Path) -> None:
    """Put a finished file in the place of another in one step. The draft stays where it is when that fails."""
    waited_out(path, lambda: os.replace(draft, path))


def write_json(path: Path, value: Any) -> None:
    """Write a JSON file in one step, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    draft.write_text(json.dumps(value, indent=1), encoding="utf-8")
    try:
        replace_file(draft, path)
    except BaseException:
        draft.unlink(missing_ok=True)
        raise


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
