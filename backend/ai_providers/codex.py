"""Codex, with GPT.

Where each option comes from: `codex exec --help` and `codex exec resume --help` of codex-cli 0.180.0-alpha.5.1
(exec, resume, --sandbox, --cd, --skip-git-repo-check, -m, -c, --output-last-message, - for standard input);
`codex login status` and `codex debug models` from the same program's help. The keys under sandbox_workspace_write and
model_reasoning_effort are Codex's own config names. Real jobs have been run with these options.
"""
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from backend.ai_providers.base import INSIDE, SAID_LENGTH, Outcome, Provider, Task, ask, last_words, says_yes

SESSION_LINE = re.compile(r"^session id: ([0-9a-fA-F-]{36})\s*$", re.MULTILINE)
# The sandbox may write to the usual temporary folders unless told not to.
ONLY_WORKSPACE = [
    "-c", "sandbox_workspace_write.exclude_tmpdir_env_var=true",
    "-c", "sandbox_workspace_write.exclude_slash_tmp=true",
]
EFFORT_LABELS = {"xhigh": "Extra high"}


class Codex(Provider):
    """The command line inside the Codex app."""

    id = "codex"
    name = "Codex (GPT)"
    not_signed_in = "The Codex app is installed but not signed in. Press Sign in in the settings, on the AI tab."
    level = INSIDE
    containment = "Codex runs in its own sandbox, which cannot write outside the AI work folder."
    company = "OpenAI"
    adds = "Codex adds your own Codex instruction files and settings, as it does everywhere."
    sign_in_words = ("login",)
    sign_in_help = "Sign in with your OpenAI account in the browser that opens."

    def find(self) -> str | None:
        """The program inside the installed app, which moves to a new folder on every update."""
        try:
            answer = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation"],
                capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError:
            return None
        folder = answer.stdout.strip()
        path = Path(folder) / "app" / "resources" / "codex.exe"
        return str(path) if folder and path.is_file() else None

    def is_signed_in(self, program: str) -> bool | None:
        """Whether Codex says it is signed in."""
        return says_yes(program, "login", "status")

    def choices(self, program: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """What Codex lists."""
        return read_models(list_models(program))

    def command(self, task: Task) -> list[str]:
        """Give the brief to the model's own session, or to a new one."""
        command = [task.program, "exec"]
        if task.session:
            command += ["resume", task.session, "-c", 'sandbox_mode="workspace-write"']
        else:
            command += ["--sandbox", "workspace-write", "--cd", str(task.workspace)]
        command += [*ONLY_WORKSPACE, "--skip-git-repo-check"]
        if task.model:
            command += ["-m", task.model]
        if task.effort:
            command += ["-c", f'model_reasoning_effort="{task.effort}"']
        return [*command, "--output-last-message", str(task.answer), "-"]

    def read(self, task: Task) -> Outcome:
        """The session it printed when it started, and its last message."""
        found = SESSION_LINE.search(task.log.read_text(encoding="utf-8", errors="replace"))
        said = last_words(task.log)
        if task.answer.is_file():
            said = task.answer.read_text(encoding="utf-8-sig", errors="replace")[:SAID_LENGTH].strip()
        return Outcome(found.group(1) if found else None, said)


def list_models(program: str) -> list[dict[str, Any]]:
    """Codex's list of models: its present one, or the one it shipped with when that cannot be had."""
    for extra in ([], ["--bundled"]):
        try:
            models = json.loads(ask(program, "debug", "models", *extra).stdout.decode("utf-8"))["models"]
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
            continue
        if models:
            return models
    return []


def read_models(listed: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Turn Codex's list into the choices of models and of efforts, leaving out the models it hides."""
    models = []
    efforts: dict[str, dict[str, Any]] = {}
    for entry in sorted(listed, key=lambda entry: entry.get("priority", 0)):
        if entry.get("visibility") != "list":
            continue
        levels = entry.get("supported_reasoning_levels") or []
        for level in levels:
            value = level["effort"]
            about = level.get("description")
            label = EFFORT_LABELS.get(value, value.capitalize())
            efforts.setdefault(value, {"value": value, "label": label, **({"about": about} if about else {})})
        about = entry.get("description")
        models.append({
            "value": entry["slug"],
            "label": entry.get("display_name") or entry["slug"],
            **({"about": about} if about else {}),
            "efforts": [level["effort"] for level in levels],
            "usual_effort": entry.get("default_reasoning_level") or "",
        })
    return models, list(efforts.values())
