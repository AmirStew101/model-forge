"""Google's Gemini CLI. NOT RUN YET: built from its documentation alone.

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
import os
from pathlib import Path
from typing import Any

from backend.ai_providers.base import (
    PROMPT, SAID_LENGTH, TOLD, Outcome, Provider, Task, last_words, on_path, read_events, simple_choices,
)

MODELS = {"auto": "Automatic", "pro": "Pro", "flash": "Flash", "flash-lite": "Flash-Lite"}


class Gemini(Provider):
    """The `gemini` command line."""

    id = "gemini"
    name = "Gemini"
    install = "Install Google's Gemini CLI from geminicli.com, run gemini once in a console and sign in."
    not_proven = "Built from its documentation and not run on Windows yet."
    level = TOLD
    containment = (
        "Gemini gets rules: its file tools work in the AI work folder, and it may run only Blender and Blender's Python. "
        "Nothing on the PC enforces what a script it runs there writes."
    )
    company = "Google"
    adds = "Gemini adds your own instruction files (GEMINI.md) and settings, as it does everywhere."
    has_effort = False
    sign_in_variables = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS")

    def find(self) -> str | None:
        """The program on the PATH, or where npm puts it."""
        return on_path("gemini.cmd", Path(os.environ.get("APPDATA", "")) / "npm" / "gemini.cmd") or on_path("gemini.exe")

    def choices(self, program: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Its documented names for the models."""
        return simple_choices(MODELS), []

    def command(self, task: Task) -> list[str]:
        """Give the brief to the model's own session, or to a new one."""
        # Its rules files must end in .toml.
        rules = task.rules.with_suffix(".toml")
        rules.write_text(write_rules(task.tools), encoding="utf-8")
        command = [task.program, "-p", PROMPT, "--output-format", "stream-json", "--policy", str(rules)]
        if task.model:
            command += ["--model", task.model]
        return command + (["--resume", task.session] if task.session else [])

    def read(self, task: Task) -> Outcome:
        """The session from its first event, and what it said."""
        events = read_events(task.log)
        start = next((event for event in events if event.get("type") == "init"), {})
        parts = [str(event.get("content", "")) for event in events if event.get("type") == "message" and event.get("role") == "assistant"]
        said = "".join(parts).strip()[-SAID_LENGTH:]
        end = next((event for event in reversed(events) if event.get("type") == "result"), {})
        return Outcome(start.get("session_id"), said or last_words(task.log), end.get("status") == "error")


def write_rules(tools: list[str]) -> str:
    """The rules file: write files and run the brief's programs. What else would ask is refused."""
    rules = ['[[rule]]\ntoolName = ["write_file", "replace"]\ndecision = "allow"\npriority = 100\n']
    for tool in tools:
        rules.append(
            f"[[rule]]\ntoolName = \"run_shell_command\"\ncommandPrefix = '& \"{tool}\"'\n"
            'decision = "allow"\npriority = 100\nallowRedirection = true\n'
        )
    return "\n".join(rules)
