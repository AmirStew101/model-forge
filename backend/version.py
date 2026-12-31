"""Know whether the app's files have changed since it was started. Standard library only."""
import hashlib
import threading
import time
from pathlib import Path
from typing import Any

from backend.common import ROOT, WEB

CODE = ("run.py", "requirements.txt", "backend", "engine", "tools")
CODE_ENDINGS = (".py", ".md", ".txt")
LEFT_OUT = "__pycache__"
KEPT_SECONDS = 3


def fingerprint(places: list[Path], endings: tuple[str, ...] | None = None) -> str:
    """A short text that changes when a file is added, removed or written: from names, sizes and times, not contents."""
    found = hashlib.sha256()
    for place in places:
        files = [place] if place.is_file() else sorted(place.rglob("*"))
        for path in files:
            if LEFT_OUT in path.parts or not path.is_file() or (endings and path.suffix.lower() not in endings):
                continue
            about = path.stat()
            found.update(f"{path.relative_to(ROOT).as_posix()}|{about.st_size}|{about.st_mtime_ns}\n".encode())
    return found.hexdigest()[:16]


def read_files() -> tuple[str, str]:
    """The fingerprints of the whole app and of the page alone."""
    page = fingerprint([WEB])
    code = fingerprint([ROOT / name for name in CODE], CODE_ENDINGS)
    return hashlib.sha256(f"{code}{page}".encode()).hexdigest()[:16], page


class Version:
    """The files as they were at the start, beside what they are now."""

    def __init__(self) -> None:
        """Take the fingerprint of what this program was started from."""
        self._lock = threading.Lock()
        self._started, self._page = read_files()
        self._now, self._looked = self._started, time.monotonic()

    def state(self) -> dict[str, Any]:
        """Both fingerprints, whether they differ, and the page's. The files are looked at every few seconds at most."""
        with self._lock:
            if time.monotonic() - self._looked > KEPT_SECONDS:
                self._now, self._page = read_files()
                self._looked = time.monotonic()
            return {"started": self._started, "now": self._now, "changed": self._now != self._started, "page": self._page}
