"""Find Blender on this PC. Standard library only."""
import os
import re
import shutil
import subprocess
from pathlib import Path

# The only version the app was tested with. The check calls an older one missing.
TESTED = (5, 3)
# Set to anything, this makes every search find nothing, to test the app without Blender.
HIDDEN = "MODEL_FORGE_HIDE_BLENDER"
VERSION = re.compile(r"(\d+)\.(\d+)")
STEAM_FOLDER = re.compile(r'"path"\s+"([^"]+)"')


def version_in(text: str) -> tuple[int, int]:
    """The first version number in a text, or (0, 0)."""
    found = VERSION.search(text)
    return (int(found.group(1)), int(found.group(2))) if found else (0, 0)


def installed() -> list[Path]:
    """Blenders under Program Files, the newest first."""
    found = []
    for variable in ("ProgramFiles", "ProgramW6432"):
        folder = Path(os.environ.get(variable, "")) / "Blender Foundation"
        found += [path for path in folder.glob("Blender*/blender.exe") if path not in found]
    return sorted(found, key=lambda path: version_in(path.parent.name), reverse=True)


def from_steam() -> list[Path]:
    """Blender in any of Steam's libraries."""
    steam = Path(os.environ.get("ProgramFiles(x86)", "")) / "Steam"
    listing = steam / "steamapps" / "libraryfolders.vdf"
    folders = [steam]
    if listing.is_file():
        text = listing.read_text(encoding="utf-8", errors="replace")
        folders += [Path(path.replace("\\\\", "\\")) for path in STEAM_FOLDER.findall(text)]
    return [path for folder in folders if (path := folder / "steamapps" / "common" / "Blender" / "blender.exe").is_file()]


def from_store() -> list[Path]:
    """Blender from the Microsoft Store."""
    command = "(Get-AppxPackage -Name BlenderFoundation.Blender*).InstallLocation"
    try:
        answer = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    folders = [Path(line.strip()) for line in answer.stdout.splitlines() if line.strip()]
    return [path for folder in folders if (path := folder / "Blender" / "blender.exe").is_file()]


def find_blender() -> Path | None:
    """Blender on the PATH, else the newest installed one, else Steam's or the Microsoft Store's; None when there is none."""
    if os.environ.get(HIDDEN):
        return None
    on_path = shutil.which("blender.exe")
    if on_path:
        return Path(on_path)
    for search in (installed, from_steam, from_store):
        found = search()
        if found:
            return found[0]
    return None


def ask_version(blender: Path) -> tuple[int, int] | None:
    """Start Blender to ask its version; None when it does not start."""
    try:
        answer = subprocess.run(
            [str(blender), "--version"],
            capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    line = next((line for line in answer.stdout.splitlines() if line.startswith("Blender ")), "")
    return version_in(line) if line else None
