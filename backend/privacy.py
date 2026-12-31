"""Keep the name of this PC's user, and keys, out of what leaves the PC: the AI's folder and a packed copy of the app."""
import gzip
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO

from backend.common import ForgeError

try:
    from compression import zstd
except ImportError:
    # Before Python 3.14 this comes from a package of its own.
    try:
        from backports import zstd
    except ImportError:
        zstd = None

SCAN_BLOCK = 4 * 1024 * 1024
OVERLAP = 400
SHORTEST_OWN_NAME = 5
# User names that are also ordinary words. They are looked for only as a part of a path.
ORDINARY = {"admin", "administrator", "default", "desktop", "guest", "laptop", "model", "models", "office", "owner", "public", "student"}
SECRETS = re.compile(
    rb"\bsk-[A-Za-z0-9_-]{20,}|\bAIza[A-Za-z0-9_-]{30,}|\bgh[pousr]_[A-Za-z0-9]{30,}"
    rb"|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:api[_-]?key|secret|password)\s*[=:]\s*[\"'][^\"']{8,}"
)


def user_names() -> list[str]:
    """What the PC calls its user."""
    return sorted({Path.home().name.lower(), os.environ.get("USERNAME", Path.home().name).lower()})


def is_telling(name: str) -> bool:
    """Whether a user name gives its owner away by itself, being neither very short nor an ordinary word."""
    return len(name) >= SHORTEST_OWN_NAME and name not in ORDINARY


def private_texts() -> list[str]:
    """What gives the user away in a text, in lower case: their profile folder and, when it is telling, their name."""
    names = user_names()
    paths = [f"users{slash}{name}" for name in names for slash in ("\\", "\\\\", "/")]
    return paths + [name for name in names if is_telling(name)]


@lru_cache(maxsize=1)
def private_pattern() -> re.Pattern[bytes]:
    """A search for those texts, in any case, as plain text or as Windows stores it."""
    forms = [re.escape(form) for text in private_texts() for form in (text.encode(), text.encode("utf-16-le"))]
    return re.compile(rb"(?i:" + b"|".join(forms) + rb")")


def holds_name(data: bytes) -> bool:
    """Whether the user's name is in some data."""
    return private_pattern().search(data) is not None


def open_unpacked(path: Path) -> BinaryIO:
    """Open a file for reading, unpacking a compressed Blender file."""
    with path.open("rb") as stream:
        start = stream.read(4)
    if start == b"\x28\xb5\x2f\xfd" and zstd is not None:
        return zstd.open(path, "rb")
    if start.startswith(b"\x1f\x8b"):
        return gzip.open(path, "rb")
    return path.open("rb")


def what_is_private(path: Path) -> str | None:
    """Say what in a file should not leave the PC: "name" or "key"; None when there is nothing."""
    is_text = path.suffix.lower() not in (".blend", ".glb", ".exe", ".png", ".ico")
    before = b""
    with open_unpacked(path) as stream:
        while block := stream.read(SCAN_BLOCK):
            window = before + block
            if holds_name(window):
                return "name"
            if is_text and SECRETS.search(window):
                return "key"
            before = block[-OVERLAP:]
    return None


def refuse(found: str | None, what: str) -> None:
    """Refuse to give the AI something in which the user's name or a key was found."""
    if found == "name":
        raise ForgeError(
            f"The {what} holds your Windows user name, so it was not given to the AI. "
            "You can turn this rule off in the settings, under AI."
        )
    if found == "key":
        raise ForgeError(f"The {what} seems to hold a key or password, so it was not given to the AI.")


def check_file(path: Path, what: str, hide_name: bool) -> None:
    """Refuse a file for the AI that holds a key or, when it is to be kept from it, the user's name."""
    found = what_is_private(path)
    refuse(None if found == "name" and not hide_name else found, what)


def check_text(text: str, what: str, hide_name: bool) -> None:
    """Refuse a text for the AI that holds a key or, when it is to be kept from it, the user's name."""
    data = text.encode("utf-8")
    if hide_name and holds_name(data):
        refuse("name", what)
    if SECRETS.search(data):
        refuse("key", what)


def ai_folder_problem(folder: str) -> str | None:
    """Why a folder cannot be the AI's while the user's name is kept from it, or None."""
    real = Path(folder).resolve()
    is_named = any(part.lower() == name for part in real.parts for name in user_names())
    if not is_named and not real.is_relative_to(Path.home().resolve().parent):
        return None
    drive = Path.home().drive or "C:"
    return (
        f"The AI work folder, {folder}, shows your Windows user name to the AI. Choose a folder outside "
        f"{Path.home().parent}, such as {drive}\\ModelForgeAI, or turn off \"Keep my user name from the AI\"."
    )
