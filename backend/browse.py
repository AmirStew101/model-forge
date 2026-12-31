"""List folders and files for the page's Browse dialog. Nothing is opened, changed or created."""
import ctypes
import os
import stat
import string
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.common import ForgeError

LEFT_OUT = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM


def read_folder(text: str, root: Path | None) -> Path:
    """The real folder a path means; a file means the folder it is in. Links are followed before anything is checked."""
    cleaned = text.strip().strip('"')
    if cleaned.startswith(("\\\\", "//")):
        raise ForgeError("Only folders on this PC's own drives can be shown.")
    path = root / cleaned if root else Path(cleaned)
    if not path.is_absolute():
        raise ForgeError("Give the full path of the folder, starting with the drive.")
    try:
        real = path.resolve()
        if root and not real.is_relative_to(root):
            raise ForgeError(f"Only folders inside {root} can be chosen here.", 403)
        if real.is_file():
            real = real.parent
        if not real.is_dir():
            raise ForgeError(f"There is no folder {path}", 404)
    except (OSError, ValueError) as error:
        raise ForgeError(f"The folder {cleaned} cannot be read.", 403) from error
    return real


def browse(path: str, want: str, ext: str, inside: str) -> dict[str, Any]:
    """List a folder: its folders and, when files are wanted, its files with one of the endings.

    `inside` is a folder that the listing never leaves, also not through a link.
    """
    if want not in ("file", "folder"):
        raise ForgeError("Browse can look for a file or a folder.")
    root = read_folder(inside, None) if inside.strip() else None
    folder = read_folder(path, root)
    endings = tuple(f".{part.strip().lstrip('.').lower()}" for part in ext.split(",") if part.strip())
    folders, files = [], []
    try:
        entries = list(os.scandir(folder))
    except OSError as error:
        raise ForgeError(f"The folder {folder} cannot be read.", 403) from error
    for entry in entries:
        try:
            details = entry.stat(follow_symlinks=False)
            if details.st_file_attributes & LEFT_OUT or (root and leads_out(entry, root)):
                continue
            if entry.is_dir():
                folders.append(entry.name)
            elif want == "file" and (not endings or entry.name.lower().endswith(endings)):
                changed = datetime.fromtimestamp(details.st_mtime, timezone.utc)
                files.append({"name": entry.name, "bytes": details.st_size, "modified": f"{changed:%Y-%m-%dT%H:%M:%SZ}"})
        except OSError:
            continue
    is_top = folder.parent == folder or folder == root
    return {
        "path": str(folder),
        "parent": None if is_top else str(folder.parent),
        "drives": [] if root else list_drives(),
        "folders": sorted(folders, key=str.casefold),
        "files": sorted(files, key=lambda file: file["name"].casefold()),
    }


def list_drives() -> list[str]:
    """The drives of this PC, such as C:\\."""
    present = ctypes.windll.kernel32.GetLogicalDrives()
    return [f"{letter}:\\" for place, letter in enumerate(string.ascii_uppercase) if present >> place & 1]


def leads_out(entry: os.DirEntry[str], root: Path) -> bool:
    """Whether an entry is a link to somewhere outside the root."""
    if not entry.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    return not Path(entry.path).resolve().is_relative_to(root)
