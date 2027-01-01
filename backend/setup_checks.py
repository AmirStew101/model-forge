"""What the app needs, whether it is there, and how to get it. Used by the Setup panel and by `run.py --check`.

Standard library only, because it also runs before the app's packages are installed.
"""
import ctypes
import importlib.util
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.common import LOGS, ROOT, WORKSPACE, ForgeError
from backend.instance import choose_port, find_running
from backend.privacy import ai_folder_problem
from backend.settings import DEFAULTS, TOOLS, Settings
from engine.find_blender import TESTED, ask_version

LOWEST_PYTHON = (3, 11)
PACKAGES = ("fastapi", "uvicorn", "numpy")
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
PAGE_FILES = ("three.module.js", "three.core.js", "addons/loaders/GLTFLoader.js", "addons/controls/OrbitControls.js")
SHORTCUT = "Model Forge"
SHORTCUTS_TRIED = 9
DESKTOP_FOLDER = 0x10
SIGNED_IN = {True: " (signed in)", False: " (not signed in)", None: ""}
AGAIN = "Get a fresh copy of the app and put this folder back from it."


def text_fix(text: str) -> dict[str, str]:
    """A fix the person does outside the app."""
    return {"kind": "text", "text": text}


def setting_fix(setting: str, text: str) -> dict[str, str]:
    """A fix that is a setting."""
    return {"kind": "setting", "setting": setting, "text": text}


def result(name: str, title: str, state: str, detail: str, fix: dict[str, str] | None = None) -> dict[str, Any]:
    """One check's answer; `state` is ok, missing (the app needs it) or optional (it is missing and can stay so)."""
    return {"id": name, "title": title, "state": state, "detail": detail, "fix": fix}


def check_python(_settings: Settings) -> dict[str, Any]:
    """The Python this runs with."""
    version = ".".join(map(str, sys.version_info[:3]))
    if sys.version_info >= LOWEST_PYTHON:
        return result("python", "Python", "ok", f"Python {version}.")
    lowest = ".".join(map(str, LOWEST_PYTHON))
    return result("python", "Python", "missing", f"This is Python {version}.", text_fix(f"Install Python {lowest} or newer from python.org."))


def check_packages(_settings: Settings) -> dict[str, Any]:
    """The app's Python packages, in its own .venv."""
    if Path(sys.prefix).resolve() == (ROOT / ".venv").resolve():
        lacking = [name for name in PACKAGES if importlib.util.find_spec(name) is None]
        is_there = not lacking
    else:
        is_there = VENV_PYTHON.is_file() and runs([str(VENV_PYTHON), "-c", f"import {', '.join(PACKAGES)}"])
    if is_there:
        return result("packages", "Python packages", "ok", "Installed in the app's own .venv folder.")
    fix = text_fix("Run: python run.py --setup")
    return result("packages", "Python packages", "missing", "The app's packages are not installed yet.", fix)


def runs(command: list[str]) -> bool:
    """Whether a short program ends without a fault."""
    try:
        return subprocess.run(command, capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def check_page(_settings: Settings) -> dict[str, Any]:
    """The library the 3D view uses, which comes with the app."""
    folder = ROOT / "web" / "vendor" / "three"
    lacking = [name for name in PAGE_FILES if not (folder / name).is_file()]
    if not lacking:
        return result("page", "3D view", "ok", "Its files are in web\\vendor.")
    return result("page", "3D view", "missing", f"web\\vendor\\three lacks {', '.join(lacking)}.", text_fix(AGAIN))


def check_blender(settings: Settings) -> dict[str, Any]:
    """Blender: found, new enough, and able to start."""
    title = "Blender"
    problem = settings.edits_problem()
    wanted = ".".join(map(str, TESTED))
    browse = setting_fix("blender", f"Install Blender {wanted} or newer from blender.org, or choose where blender.exe is.")
    if problem:
        return result("blender", title, "missing", f"{problem.split('. ')[0]}. Without it you can look and compare, but not edit or audit.", browse)
    path = settings.all()["blender"]
    version = ask_version(Path(path))
    if version is None:
        return result("blender", title, "missing", f"{path} does not start.", browse)
    shown = ".".join(map(str, version))
    if version < TESTED:
        return result("blender", title, "missing", f"Blender {shown} is too old: the app is made for {wanted}.", browse)
    newer = "" if version == TESTED else f" The app was tested with {wanted}."
    return result("blender", title, "ok", f"Blender {shown} at {path}.{newer}")


def check_tools(settings: Settings) -> dict[str, Any]:
    """The animation checker and the audit's scripts: whether those from the settings are used, or the app's own."""
    title, used = "Checker and audit scripts", []
    for name, (tool, file) in TOOLS.items():
        own, given = Path(DEFAULTS[name]), Path(settings.all()[name])
        try:
            folder = settings.tool_folder(name)
        except ForgeError as error:
            fix = setting_fix(name, "Get a fresh copy of the app and put its tools folder back from it, or choose a folder that has this tool.")
            return result("tools", title, "missing", error.message, fix)
        if folder != own:
            used.append(f"{tool}: from the folder in the settings, {folder}.")
        elif given != own:
            used.append(f"{tool}: the app's own, because there is no {file} in the folder from the settings, {given}.")
        else:
            used.append(f"{tool}: the app's own.")
    return result("tools", title, "ok", " ".join(used))


def check_folders(_settings: Settings) -> dict[str, Any]:
    """The two folders the app writes in."""
    for folder in (WORKSPACE, LOGS):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                pass
        except OSError:
            fix = text_fix("Move the app's folder to a place you can write in, such as your Documents folder.")
            return result("folders", "Library folder", "missing", f"The app cannot write in {folder}.", fix)
    return result("folders", "Library folder", "ok", f"Your models are kept in {WORKSPACE}.")


def check_port(forced: int | None) -> dict[str, Any]:
    """The port the next start uses. The running app does not ask this about itself."""
    title = "Port"
    running = find_running()
    if running is not None:
        return result("port", title, "ok", f"Model Forge is already running, on port {running['port']}.")
    try:
        taken, remark = choose_port(forced)
    except ForgeError as error:
        return result("port", title, "missing", error.message, text_fix("Close the program that uses it, or use another port."))
    port = taken.getsockname()[1]
    taken.close()
    return result("port", title, "ok", remark or f"Port {port} is free.")


def check_ai(settings: Settings) -> dict[str, Any]:
    """The AI that works on notes: which is chosen, and which are on this PC."""
    title, chosen = "AI edits", settings.all()["ai_provider"]
    providers = settings.providers()
    there = [entry for entry in providers if entry["found"]]
    listed = ", ".join(f"{entry['name']}{SIGNED_IN[entry['signed_in']]}" for entry in there) or "none"
    told = [entry for entry in there if entry["id"] == chosen] or there
    notices = [entry["notice"] for entry in told]
    options = [{"value": entry["id"], "label": entry["name"], "signed_in": entry["signed_in"]} for entry in there]
    if chosen:
        entry = next(entry for entry in providers if entry["id"] == chosen)
        detail = f"{entry['name']} is chosen. Found on this PC: {listed}."
        if entry["problem"] is None:
            return {**result("ai", title, "ok", detail), "options": options, "notices": notices}
        fix = text_fix(entry["problem"])
    elif there:
        detail = f"No AI is chosen, so notes cannot be sent. Found on this PC: {listed}."
        fix = setting_fix("ai_provider", "Choose the AI that works on your notes, if you want one.")
    else:
        detail = "No AI program was found. Everything but Send to AI works without one."
        fix = setting_fix("ai_provider", "It works with Codex, Claude Code, the Antigravity CLI and the Gemini CLI, or with a command of your own.")
    return {**result("ai", title, "optional", detail, fix), "options": options, "notices": notices}


def check_ai_folder(settings: Settings) -> dict[str, Any]:
    """The folder the AI works in, against the rule that keeps the user's name from it."""
    values = settings.all()
    folder = values["ai_workspace_root"]
    problem = ai_folder_problem(folder) if values["hide_user_name"] else None
    if problem is None:
        return result("ai_folder", "AI work folder", "ok", f"AI edits work in {folder}.")
    fix = setting_fix("ai_workspace_root", "Choose a folder outside your user folder, or turn that rule off.")
    return result("ai_folder", "AI work folder", "optional", problem, fix)


def check_game(settings: Settings) -> dict[str, Any]:
    """The game project that models can be sent to."""
    problem = settings.game_problem()
    if problem is None:
        return result("game", "Game folder", "ok", f"Models can be sent to {settings.all()['game_dir']}.")
    fix = setting_fix("game_dir", "Choose your game project's folder, if you want to send models to it.")
    return result("game", "Game folder", "optional", "No game folder is set, so Send to game is off.", fix)


def check_shortcut(_settings: Settings) -> dict[str, Any]:
    """The shortcut on the Desktop."""
    name = shortcut_name()
    if name:
        return result("shortcut", "Desktop shortcut", "ok", f'"{name}" on your Desktop opens this copy.')
    fix = {"kind": "action", "action": "shortcut", "text": "Make a Desktop shortcut"}
    if (desktop() / f"{SHORTCUT}.lnk").is_file():
        detail = f'"{SHORTCUT}" on your Desktop opens another copy, and may belong to whoever uses that one. It is left as it is.'
        fix = {**fix, "text": f'Make a second shortcut for this copy, "{SHORTCUT} ({ROOT.name})"'}
        return result("shortcut", "Desktop shortcut", "optional", detail, fix)
    return result("shortcut", "Desktop shortcut", "optional", "There is no shortcut on your Desktop.", fix)


def desktop() -> Path:
    """The user's Desktop folder, wherever Windows keeps it."""
    text = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, DESKTOP_FOLDER, None, 0, text)
    return Path(text.value or Path.home() / "Desktop")


CHECKS: tuple[Callable[[Settings], dict[str, Any]], ...] = (
    check_python, check_packages, check_page, check_blender, check_tools, check_folders,
    check_ai, check_ai_folder, check_game, check_shortcut,
)


def run_checks(settings: Settings) -> list[dict[str, Any]]:
    """Every check, in the order they are best fixed."""
    return [check(settings) for check in CHECKS]


def missing_ids(checks: list[dict[str, Any]]) -> list[str]:
    """The essential things that are missing."""
    return [check["id"] for check in checks if check["state"] == "missing"]


def is_ready(checks: list[dict[str, Any]]) -> bool:
    """Whether everything the app cannot do without is there."""
    return not missing_ids(checks)


def opens_this_copy(shortcut: Path) -> bool:
    """Whether a shortcut opens this copy of the app; one to another copy does not count."""
    data = shortcut.read_bytes().lower()
    target = str(ROOT / "Model Forge.exe").lower()
    return target.encode("utf-16-le") in data or target.encode(errors="replace") in data


def shortcut_name() -> str | None:
    """The name of the Desktop's shortcut to this copy, or None."""
    names = sorted(desktop().glob(f"{SHORTCUT}*.lnk"), key=lambda path: len(path.name))
    return next((path.stem for path in names if opens_this_copy(path)), None)


def make_shortcut() -> str:
    """Put a shortcut to this copy on the Desktop and return its name. One to another copy is never replaced."""
    if not (ROOT / "Model Forge.exe").is_file():
        raise ForgeError("Model Forge.exe is not in the app's folder. Build it with launcher\\build.ps1 first.")
    own = f"{SHORTCUT} ({ROOT.name})"
    said = ""
    for name in (shortcut_name() or SHORTCUT, own, *(f"{own} {number}" for number in range(2, SHORTCUTS_TRIED))):
        said = run_shortcut_script(name)
        made = shortcut_name()
        if made:
            return made
    raise ForgeError(said or "Windows did not make the shortcut.")


def run_shortcut_script(name: str) -> str:
    """Try to make a shortcut of one name and return what the script said."""
    script = ROOT / "launcher" / "install_shortcut.ps1"
    try:
        answer = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Name", name],
            capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return answer.stdout.strip().replace("\n", " ")
