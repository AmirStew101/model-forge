"""Google's Antigravity CLI, `agy`: what a personal Google account signs in to, now that the Gemini CLI takes none.

Where each option comes from: `agy --help` of Antigravity CLI 1.6.7, and antigravity.google/docs:
- cli/headless: -p, --output-format stream-json with its init, step_update and result events, --conversation, and that an
  action nobody can approve is refused while the run goes on and still ends with 0.
- cli/reference: --model, --mode, --disable-slash-commands, --settings ("for this session only, never saved"),
  `agy models`, which prints one model to a line as its name, a tab and its title, and `agy login --status`, which ends
  with 0 when signed in and 1 when not. A model's name carries its effort, so --effort is not used.
- permissions: the rules, and that a rule for a command in a Windows shell has to be a `regex:` one.
- settings: that its file tools stay in the workspace, and which settings change that.

Real jobs have been run with these options. The option that approves every request is never used, and neither is its sandbox, which on Windows makes every folder
outside the user's own read-only. The user's own instruction files, rules, skills and plugins stay on.

What one-command runs of 1.6.7 showed: --settings takes the rules; `command(regex:python .*)` lets through `python` with
any arguments, and `command(regex:python)` only the bare word; a rule is matched from the start of the line, so a second
command joined on with `;` runs too; its file tools refuse a path outside the work folder; and the first refused action
ends the run with status SUCCESS, an empty response and the action under `denied_actions`.
"""
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from backend.ai_providers.base import (
    BLENDER_NAME, NAMED_RULES, PROMPT, PYTHON_NAME, SAID_LENGTH, TOLD, Outcome, Provider, Task, ask, on_path, read_events, says_yes,
    simple_choices,
)

# Nothing for the model: the one the account uses by itself.
USUAL_MODEL = {"": "Your account's usual model"}
# File edits in the work folder need no approval; commands do, and only the brief's two programs have a rule.
MODE = "accept-edits"
DONE = "SUCCESS"
# Its run ends at the first action that is refused, with nothing said. So the brief and the prompt keep the AI from trying
# one, and a run that ended that way is taken up again in the same conversation.
RULES = (
    f"{NAMED_RULES} Run no other shell command at all, not even to list a folder or to read a file: the first command that "
    "is refused ends this whole run with nothing done. List, read and search with the file tools."
)
SHELL_RULE = (
    f"Use your shell only for commands that start with `{PYTHON_NAME}` or `{BLENDER_NAME}`. Any other shell command, even one "
    "that only lists files, is refused and ends this run at once: list, read and search with your file tools."
)


class Antigravity(Provider):
    """The `agy` command line."""

    id = "antigravity"
    name = "Antigravity"
    not_signed_in = "The Antigravity CLI is installed but not signed in. Press Sign in in the settings, on the AI tab."
    level = TOLD
    containment = (
        "Antigravity gets rules: its file tools work in the AI work folder, and it may run only Blender and Blender's Python. "
        "Nothing on the PC enforces what a script it runs there writes."
    )
    brief_rules = RULES
    company = "Google"
    adds = "Antigravity adds your own instruction files (GEMINI.md, AGENTS.md), rules, skills, plugins and settings, as it does everywhere."
    has_effort = False
    sign_in_variables = ("GEMINI_API_KEY",)
    sign_in_words = ("login",)
    sign_in_help = "Sign in with your Google account in the browser that opens."

    def find(self) -> str | None:
        """The program on the PATH, or where its installer puts it."""
        return on_path("agy.exe", Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe")

    def is_signed_in(self, program: str) -> bool | None:
        """Whether it says it is signed in."""
        return says_yes(program, "login", "--status")

    def choices(self, program: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """The account's own model first, then every model it lists."""
        return simple_choices({**USUAL_MODEL, **list_models(program)}), []

    def command(self, task: Task) -> list[str]:
        """Point it at the brief, in the model's own conversation or in a new one. It reads no prompt from standard input."""
        rules = task.rules.with_suffix(".json")
        rules.write_text(json.dumps(allowed()), encoding="utf-8")
        brief = task.brief.relative_to(task.workspace)
        prompt = task.reminder or f"The brief is the file {brief} in this folder: read it with your file tool. {PROMPT} {SHELL_RULE}"
        command = [
            task.program, "-p", prompt, "--output-format", "stream-json", "--mode", MODE, "--settings", str(rules),
            "--disable-slash-commands",
        ]
        if task.model:
            command += ["--model", task.model]
        return command + (["--conversation", task.session] if task.session else [])

    def after_refusal(self, outcome: Outcome) -> str | None:
        """Go on in the same conversation, told what was refused and what the shell is for."""
        if not outcome.refused or not outcome.session:
            return None
        return reminder(outcome.refused[-1])

    def read(self, task: Task) -> Outcome:
        """The conversation from its first event, its answer from the last, and what it was refused from the steps between."""
        events = read_events(task.log)
        start = next((event for event in events if event.get("event") == "init"), {})
        end = next((event.get("result") or {} for event in reversed(events) if event.get("event") == "result"), {})
        said = str(end.get("response") or end.get("error") or "")[:SAID_LENGTH].strip()
        session = end.get("conversation_id") or start.get("conversation_id")
        if not end or end.get("status") != DONE:
            # The conversation may be what failed, so the next job starts a new one.
            lines = notices(task.log)
            return Outcome(None, said or (lines[-1][:SAID_LENGTH] if lines else ""), True, refusals(events))
        return Outcome(session, said, False, refusals(events))


def reminder(refused: str) -> str:
    """What to say to a conversation whose run ended at a refused action."""
    return f"Your last action was refused, which ended the run: {refused}. {SHELL_RULE} Go on with the brief from where you stopped."


def list_models(program: str) -> dict[str, str]:
    """{name: title} of the models it lists; nothing when it cannot say, as when it is not signed in."""
    try:
        lines = ask(program, "models").stdout.decode("utf-8", errors="replace").splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return {}
    pairs = (line.split("\t", 1) for line in lines if "\t" in line)
    return {name.strip(): title.strip() for name, title in pairs if name.strip()}


def allowed() -> dict[str, Any]:
    """What it may run without asking; everything else that would ask is refused.

    Each word of a rule is matched against a word of the command: the name alone lets through only the bare name.
    """
    return {"permissions": {"allow": [f"command(regex:{name} .*)" for name in (PYTHON_NAME, BLENDER_NAME)]}}


def notices(log: Path) -> list[str]:
    """What it printed beside its events: its own messages, one to a line."""
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("{")]


def refusals(events: list[dict[str, Any]]) -> list[str]:
    """The actions it was refused: each tool step that ended on its permission check, with what it was given."""
    refused = []
    for event in events:
        step = event.get("step_update") or {}
        info = step.get("tool_info") or {}
        if step.get("state") == "ERROR" and "permission" in str((info.get("error") or {}).get("message", "")):
            given = info.get("parameters") or {}
            what = given.get("CommandLine") or given.get("Path") or ""
            refused.append(f"{info.get('name', 'a tool')} {what}".strip()[:120])
    return refused
