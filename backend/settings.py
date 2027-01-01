"""The app's settings: where the programs and folders it uses are, and how it uses the AI. Standard library only."""
import re
import threading
from pathlib import Path
from typing import Any

from backend.ai_choices import AiChoices, State, describe, efforts_of, problem_of, usual_effort, usual_model
from backend.ai_providers import PROVIDERS
from backend.common import ROOT, WORKSPACE, ForgeError, read_json, write_json
from backend.privacy import ai_folder_problem
from engine.find_blender import find_blender

SETTINGS_FILE = WORKSPACE / "settings.json"
# Empty: found when it is needed, or not set.
DEFAULTS: dict[str, Any] = {
    # The app's own; pythonw.exe, which the desktop app runs with, has no output to read.
    "python_numpy": str(ROOT / ".venv" / "Scripts" / "python.exe"),
    "blender": "",
    "checker_dir": str(ROOT / "tools" / "checker"),
    "modeling_scripts_dir": str(ROOT / "tools" / "modeling"),
    "game_dir": "",
    # One of the providers, or empty for no AI. Each has its own program, model and effort, or command line.
    "ai_provider": "",
    "ai.codex.program": "",
    "ai.codex.model": "",
    "ai.codex.effort": "",
    "ai.claude.program": "",
    "ai.claude.model": "",
    "ai.claude.effort": "",
    "ai.gemini.program": "",
    "ai.gemini.model": "",
    # The user's own decision; the app never turns it on.
    "ai.gemini.trust_folder": False,
    "ai.antigravity.program": "",
    "ai.antigravity.model": "",
    "ai.custom.command": "",
    "ai.custom.model": "",
    "ai_workspace_root": str(WORKSPACE / "ai"),
    "hide_user_name": True,
    # Whether the app's window fills the screen when it is opened.
    "open_maximized": True,
}
# The tools that come with the app, by the setting that names another place for each: what it is called, and the file
# that shows it is in a folder. The default of the setting is the app's own place.
TOOLS = {
    "checker_dir": ("The animation checker", "check_anims.py"),
    "modeling_scripts_dir": ("The modeling scripts", "audit_mesh.py"),
}
FOLDERS = ("checker_dir", "modeling_scripts_dir", "game_dir", "ai_workspace_root")
AI_PROGRAMS = ("ai.codex.program", "ai.claude.program", "ai.gemini.program", "ai.antigravity.program")
PROGRAMS = ("python_numpy", "blender", *AI_PROGRAMS)
# The names from when Codex was the only AI. They are still read, and taken as Codex's.
OLD_NAMES = {"codex": "ai.codex.program", "ai_model": "ai.codex.model", "ai_effort": "ai.codex.effort"}
YES_OR_NO = {"true": True, "on": True, "yes": True, "false": False, "off": False, "no": False}
NO_BLENDER = "Blender was not found on this PC. Install it from blender.org, or choose where it is in the settings."
NO_AI = "No AI is chosen. Choose one in the settings, on the AI tab."
NO_GAME = "No game folder is set. Choose it in the settings, on the Programs tab."


def read_value(name: str, value: Any) -> Any:
    """Check one setting's new value and return it; an empty text goes back to the default."""
    if name not in DEFAULTS:
        raise ForgeError(f"There is no setting called {name}.")
    if isinstance(DEFAULTS[name], bool):
        if isinstance(value, str) and value.strip().lower() in YES_OR_NO:
            return YES_OR_NO[value.strip().lower()]
        if isinstance(value, bool) or value == "":
            return value
        raise ForgeError(f"The setting {name} is either on or off.")
    if not isinstance(value, str):
        raise ForgeError(f"The setting {name} must be text.")
    value = value.strip()
    if name in FOLDERS + PROGRAMS:
        value = value.strip('"')
    if value and name in FOLDERS + PROGRAMS and not Path(value).is_absolute():
        raise ForgeError(f"Give the full path for {name}, starting with the drive.")
    if value and name.endswith((".model", ".effort")) and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/\[\]-]*", value):
        raise ForgeError(f"The setting {name} must be one word.")
    if value and name == "ai_provider" and value not in PROVIDERS:
        raise ForgeError(f"There is no AI called {value}. Choose one of: {', '.join(PROVIDERS)}.")
    return value


def with_new_names(saved: dict[str, Any]) -> dict[str, Any]:
    """Saved settings with the old names of Codex's changed to the new ones.

    A file with an AI model and no provider is from when Codex was the only AI, so it stays on Codex.
    """
    renamed = {OLD_NAMES.get(name, name): value for name, value in saved.items()}
    if "ai_model" in saved and "ai_provider" not in saved:
        renamed["ai_provider"] = "codex"
    return renamed


class Settings:
    """The saved settings over the defaults, read from disk once."""

    def __init__(self) -> None:
        """Load what the user has changed."""
        self._lock = threading.Lock()
        self._changed: dict[str, Any] = with_new_names(read_json(SETTINGS_FILE, {}))
        self._blender: str | None = None
        self.ai = AiChoices()

    def warm_up(self) -> None:
        """Look for the programs in the background, because they take a moment to answer."""
        threading.Thread(target=self.all, name="settings", daemon=True).start()

    def look_again_at(self, provider: str) -> None:
        """Ask one AI program again now, because the user may just have installed it or signed in."""
        if provider not in PROVIDERS:
            raise ForgeError(f"There is no AI called {provider}.", 404)
        self.ai.look_again_at(provider)

    def look_again(self) -> None:
        """Forget what was found, because the user may have installed something or signed in."""
        self._blender = None
        self.ai.forget()

    def all(self) -> dict[str, Any]:
        """Every setting: the user's own, else what was found, else the default."""
        values = {**DEFAULTS, **self._changed}
        if not values["blender"]:
            values["blender"] = self._found_blender()
        for name, state in self._ai_states(values).items():
            model, effort = f"ai.{name}.model", f"ai.{name}.effort"
            values[model] = values[model] or usual_model(state)
            if effort in values:
                values[effort] = values[effort] or usual_effort(state, values[model])
        return values

    def open_maximized(self) -> bool:
        """Whether the window is opened filling the screen, without asking the AI programs anything."""
        return self._changed.get("open_maximized", DEFAULTS["open_maximized"])

    def game_dir(self) -> str:
        """The game folder, or "" when none is set, without asking the AI programs anything."""
        return self._changed.get("game_dir", DEFAULTS["game_dir"])

    def tool_folder(self, name: str) -> Path:
        """The folder a tool is used from: the one the user set, when the tool is in it, or else the app's own."""
        title, file = TOOLS[name]
        own = Path(DEFAULTS[name])
        given = Path(self._changed.get(name, own))
        for folder in (given, own):
            if (folder / file).is_file():
                return folder
        other = "" if given == own else f"the folder from the settings, {given}, or in "
        raise ForgeError(f"{title}: there is no {file} in {other}the app's own folder, {own}.")

    def ai_state(self, provider: str) -> State:
        """What is known about one AI program."""
        return self._ai_states({**DEFAULTS, **self._changed})[provider]

    def ai_program(self, provider: str) -> str | None:
        """Where an AI program is on this PC; None when it is not there, or when there is no such program."""
        return self.ai_state(provider).program if provider in PROVIDERS else None

    def providers(self) -> list[dict[str, Any]]:
        """Every AI that can be chosen, the ones on this PC first."""
        values = {**DEFAULTS, **self._changed}
        states = self._ai_states(values)
        return sorted((describe(name, state, values) for name, state in states.items()), key=lambda entry: not entry["found"])

    def described(self) -> dict[str, Any]:
        """Every setting, which of the paths exist, what can be chosen for the AI, and what is off and why."""
        values = self.all()
        found = {name: bool(values[name]) and Path(values[name]).is_dir() for name in FOLDERS}
        for name in PROGRAMS:
            found[name] = bool(values[name]) and Path(values[name]).is_file()
        states = self._ai_states({**DEFAULTS, **self._changed})
        providers = self.providers()
        choices: dict[str, list[dict[str, Any]]] = {
            "ai_provider": [{"value": entry["id"], "label": entry["name"], "found": entry["found"]} for entry in providers],
        }
        for name, state in states.items():
            if PROVIDERS[name].has_program:
                found[f"ai.{name}.program"] = state.program is not None
            choices[f"ai.{name}.model"] = state.models
            if PROVIDERS[name].has_effort:
                choices[f"ai.{name}.effort"] = efforts_of(state, values[f"ai.{name}.model"])
        off = {"edits": self.edits_problem(), "ai": self.ai_problem(), "game": self.game_problem()}
        return {**values, "found": found, "choices": choices, "off": off, "own": sorted(self._changed.keys() & DEFAULTS.keys()),
                "providers": providers, "app_folder": str(ROOT)}

    def edits_problem(self) -> str | None:
        """Why nothing that needs Blender can run, or None."""
        blender = self.all()["blender"]
        if not blender:
            return NO_BLENDER
        return None if Path(blender).is_file() else f"Blender is not at {blender}. Choose where it is in the settings."

    def game_problem(self) -> str | None:
        """Why nothing can be sent to a game, or None."""
        folder = self.all()["game_dir"]
        if not folder:
            return NO_GAME
        return None if Path(folder).is_dir() else f"The game folder {folder} is not there. Choose it again in the settings."

    def ai_problem(self) -> str | None:
        """Why no note can go to the AI, or None."""
        values = self.all()
        chosen = values["ai_provider"]
        problem = self.edits_problem() or (problem_of(chosen, self.ai_state(chosen), values) if chosen else NO_AI)
        if problem or not values["hide_user_name"]:
            return problem
        return ai_folder_problem(values["ai_workspace_root"])

    def blender(self) -> str:
        """Blender's path, or a refusal that says how to set it."""
        problem = self.edits_problem()
        if problem:
            raise ForgeError(problem, 409)
        return self.all()["blender"]

    def folder_of(self, name: str) -> str:
        """Where a setting's path is now, for the Browse dialog to start at."""
        if name not in FOLDERS + PROGRAMS:
            raise ForgeError(f"There is no path setting called {name}.")
        path = Path(self.all()[name] or Path.home())
        return str(path if path.exists() else Path.home())

    def update(self, values: dict[str, Any]) -> dict[str, Any]:
        """Save some settings and return them all; an empty value goes back to the default.

        A new model that does not take the effort in use goes back to its own usual effort.
        """
        given = {}
        for name, value in values.items():
            name = OLD_NAMES.get(name, name)
            given[name] = read_value(name, value)
        with self._lock:
            merged = {**self._changed, **given}
            for provider in PROVIDERS:
                if given.keys() & {f"ai.{provider}.model", f"ai.{provider}.effort"}:
                    self._check_effort(merged, provider, bool(given.get(f"ai.{provider}.effort")))
            self._refuse_ai_folder(merged, given)
            self._changed = {name: value for name, value in merged.items() if value != ""}
            write_json(SETTINGS_FILE, self._changed)
        return self.all()

    def _ai_states(self, values: dict[str, Any]) -> dict[str, State]:
        """What is known about every AI program, with the ones the user gave in place of those found."""
        given = {name: values[f"ai.{name}.command" if PROVIDERS[name].has_command else f"ai.{name}.program"] for name in PROVIDERS}
        return self.ai.states(given)

    def _found_blender(self) -> str:
        """The Blender found on this PC, looked for once."""
        if self._blender is None:
            self._blender = str(find_blender() or "")
        return self._blender

    def _refuse_ai_folder(self, merged: dict[str, Any], given: dict[str, Any]) -> None:
        """Refuse an AI folder that shows the user's name while that is to be kept from the AI."""
        hides = merged.get("hide_user_name", DEFAULTS["hide_user_name"])
        if hides and given.get("ai_workspace_root"):
            problem = ai_folder_problem(given["ai_workspace_root"])
            if problem:
                raise ForgeError(problem)

    def _check_effort(self, merged: dict[str, Any], provider: str, is_chosen: bool) -> None:
        """Refuse an effort the model does not take, or drop one that was only left from another model."""
        state = self._ai_states({**DEFAULTS, **merged})[provider]
        model = merged.get(f"ai.{provider}.model") or usual_model(state)
        effort = merged.get(f"ai.{provider}.effort")
        taken = [choice["value"] for choice in efforts_of(state, model)]
        if not effort or not taken or effort in taken:
            return
        if is_chosen:
            raise ForgeError(f"{model} does not take the effort {effort}. It takes {', '.join(taken)}.")
        merged[f"ai.{provider}.effort"] = ""
