"""Write a copy of the app to give to someone else: only the shipped files, and nothing that names whoever packs it."""
import time
import zipfile
from pathlib import Path

from backend.common import APP_VERSION, ROOT
from backend.privacy import what_is_private

DIST = ROOT / "dist"
TOP = "ModelForge"
SHIPPED_FILES = (
    "run.py", "requirements.txt", "README.md", "AGENTS.md", "CLAUDE.md", "Model Forge.exe", "Model Forge.bat", ".gitignore", ".gitattributes", "LICENSE", "VERSION",
)
SHIPPED_FOLDERS = ("backend", "engine", "web", "launcher", "tools", "samples")
# Inside those folders: what Python and Blender leave behind.
LEFT_OUT_NAMES = ("__pycache__",)
LEFT_OUT_ENDINGS = (".pyc", ".log", ".tmp", ".blend1")
REASONS = {"name": "holds your Windows user name or a path in your user folder", "key": "seems to hold a key or password"}


def shipped() -> list[Path]:
    """Every file that belongs in a copy."""
    found = [ROOT / name for name in SHIPPED_FILES]
    for folder in SHIPPED_FOLDERS:
        found += sorted(path for path in (ROOT / folder).rglob("*") if path.is_file() and not is_left_out(path))
    return found


def is_left_out(path: Path) -> bool:
    """Whether a file in a shipped folder stays behind."""
    return any(part in LEFT_OUT_NAMES for part in path.relative_to(ROOT).parts) or path.suffix.lower() in LEFT_OUT_ENDINGS


def pack() -> int:
    """Check every shipped file and write the zip; refuses, naming the files, when one should not leave this PC."""
    files = shipped()
    lacking = [path for path in files if not path.is_file()]
    if lacking:
        print("Not packed. These files are missing:")
        print("\n".join(f"  {path.relative_to(ROOT)}" for path in lacking))
        return 1
    refused = [(path, found) for path in files if (found := what_is_private(path))]
    if refused:
        print("Not packed. These files should not be given away as they are:")
        print("\n".join(f"  {path.relative_to(ROOT)} {REASONS[found]}" for path, found in refused))
        return 1
    DIST.mkdir(exist_ok=True)
    target = DIST / f"ModelForge-{APP_VERSION}.zip"
    draft = target.with_suffix(".tmp")
    with zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, f"{TOP}/{path.relative_to(ROOT).as_posix()}")
    draft.replace(target)
    print(f"Wrote {target}: {len(files)} files, {target.stat().st_size / 1e6:.1f} MB.")
    return 0
