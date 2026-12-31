"""Google's Gemini CLI. Real jobs have been run with these options, on version 0.74.1 with a Gemini API key.

It signs in with a Gemini API key or a Google Cloud project: since June 2026 it takes no personal Google account, which
the Antigravity CLI does. Version 0.74.1 ends a run that nobody watches with code 41 when no sign-in is chosen, and with
code 55 in a folder that it has not been told to trust. The user lets it trust the AI work folder with a switch in the
app; the job then runs with its own variable for that, which the app never sets by itself.

Where each option comes from, in github.com/google-gemini/gemini-cli:
- docs/cli/cli-reference.md and packages/cli/src/config/config.ts: -p ("Appended to input on stdin"), --output-format,
  --model, --resume with a session's id, --policy.
- docs/cli/headless.md: the init and result events.
- docs/reference/policy-engine.md: the rules file, and that what would ask is refused when nobody can answer.
- docs/cli/trusted-folders.md: a folder that is not trusted ends the run when the user turned folder trust on. The option
  that skips that check is not used: the user trusts the folder themselves.
- docs/reference/configuration.md: its sandboxes. None is switched on here, because its native one for Windows is not
  explained there and changes the rights on files for good; one the user has set up themselves stays in force.
"""
import json
import os
from pathlib import Path
from typing import Any

from backend.ai_providers.base import (
    BLENDER_NAME, PROMPT, PYTHON_NAME, SAID_LENGTH, TOLD, TOLD_RULES, Outcome, Provider, Task, last_words, on_path, read_events,
    simple_choices,
)

MODELS = {"auto": "Automatic", "pro": "Pro", "flash": "Flash", "flash-lite": "Flash-Lite"}
# Its own codes for a run that did not start.
NO_SIGN_IN, NOT_TRUSTED = 41, 55
# Its name for the sign-in with a personal Google account, which it no longer takes.
PERSONAL_ACCOUNT = "oauth-personal"


class Gemini(Provider):
    """The `gemini` command line."""

    id = "gemini"
    name = "Gemini CLI"
    level = TOLD
    containment = (
        "Gemini gets rules: its file tools work in the AI work folder, and it may run only Blender and Blender's Python. "
        "Nothing on the PC enforces what a script it runs there writes."
    )
    brief_rules = TOLD_RULES
    company = "Google"
    account = "your own Gemini API key"
    adds = "Gemini adds your own instruction files (GEMINI.md) and settings, as it does everywhere."
    has_effort = False
    sign_in_variables = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS")
    # It has no sign-in command: started by itself it asks how to sign in, the first time.
    sign_in_words = ()
    sign_in_help = 'Choose "Use Gemini API key" there and paste your key. If it does not ask, type /auth.'
    trust_variable = "GEMINI_CLI_TRUST_WORKSPACE"

    def find(self) -> str | None:
        """The program on the PATH, or where npm puts it."""
        return on_path("gemini.cmd", Path(os.environ.get("APPDATA", "")) / "npm" / "gemini.cmd") or on_path("gemini.exe")

    def is_signed_in(self, program: str) -> bool | None:
        """Whether a sign-in that still works is chosen: a key in the environment, or anything in its settings but a personal account."""
        if any(os.environ.get(name) for name in self.sign_in_variables):
            return True
        try:
            settings = json.loads((Path.home() / ".gemini" / "settings.json").read_text(encoding="utf-8"))
            chosen = settings["security"]["auth"]["selectedType"]
        except (OSError, ValueError, KeyError, TypeError):
            return False
        return bool(chosen) and chosen != PERSONAL_ACCOUNT

    def choices(self, program: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Its documented names for the models."""
        return simple_choices(MODELS), []

    def command(self, task: Task) -> list[str]:
        """Give the brief to the model's own session, or to a new one."""
        # Its rules files must end in .toml.
        rules = task.rules.with_suffix(".toml")
        rules.write_text(write_rules(), encoding="utf-8")
        command = [task.program, "-p", PROMPT, "--output-format", "stream-json", "--policy", str(rules)]
        if task.model:
            command += ["--model", task.model]
        return command + (["--resume", task.session] if task.session else [])

    def stopped_because(self, code: int, folder: Path) -> str | None:
        """Its two reasons for not starting, each with what the user does about it."""
        if code == NO_SIGN_IN:
            return (
                "The Gemini CLI has no sign-in that works. Press Sign in in the settings, on the AI tab, and give it a Gemini API "
                "key. It takes no personal Google account: for that, choose Antigravity."
            )
        if code == NOT_TRUSTED:
            return (
                "The Gemini CLI works only in a folder it trusts. Turn on \"Trust the AI work folder\" in the settings, on the "
                "AI tab."
            )
        return None

    def read(self, task: Task) -> Outcome:
        """The session from its first event, and what it said."""
        events = read_events(task.log)
        start = next((event for event in events if event.get("type") == "init"), {})
        parts = [str(event.get("content", "")) for event in events if event.get("type") == "message" and event.get("role") == "assistant"]
        said = "".join(parts).strip()[-SAID_LENGTH:]
        end = next((event for event in reversed(events) if event.get("type") == "result"), {})
        return Outcome(start.get("session_id"), said or last_words(task.log), end.get("status") == "error")


def write_rules() -> str:
    """The rules file: write files and run the brief's programs. What else would ask is refused."""
    rules = ['[[rule]]\ntoolName = ["write_file", "replace"]\ndecision = "allow"\npriority = 100\n']
    for name in (PYTHON_NAME, BLENDER_NAME):
        rules.append(
            f"[[rule]]\ntoolName = \"run_shell_command\"\ncommandPrefix = \"{name}\"\n"
            'decision = "allow"\npriority = 100\nallowRedirection = true\n'
        )
    return "\n".join(rules)
