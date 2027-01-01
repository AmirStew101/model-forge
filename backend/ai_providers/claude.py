"""Claude Code, in its non-interactive mode.

Where each option comes from:
- `claude --help` of Claude Code 2.1.329 and code.claude.com/docs/en/cli-reference: -p, --output-format, --verbose,
  --model, --effort, --resume, --permission-mode, --permission-prompts, --tools, --settings, --strict-mcp-config,
  --no-chrome, --disable-slash-commands, and `claude auth status`, which ends with 0 when signed in and 1 when not.
- code.claude.com/docs/en/headless: standard input beside -p, the init and result events, and that a call which would ask
  is refused with `--permission-prompts none`.
- code.claude.com/docs/en/permissions: the rules, and the two settings that keep the file tools in the work folder.
- code.claude.com/docs/en/tools-reference: the names of the tools, and "On Windows, sandboxing is not supported".
- code.claude.com/docs/en/model-config: the model names and the efforts.

Real jobs have been run with these options, on Claude Code 2.1.329 with Sonnet. They showed two things about its
PowerShell tool. A rule with a wildcard is taken for a command that starts with a plain name, and never for
`& "a path" ...`, so the rules and the brief call the job's programs by name. And a command its rules refuse does not
end the run, but its refusal reads "Permission to use PowerShell has been denied", which the AI can take for the whole
shell and give up. So the brief says what the rules allow, and a run that stopped at a refusal with nothing done is
taken up again in the same conversation.

The options that skip or bypass Claude Code's permission checks are never used. The user's own hooks stay on.
"""
import json
import os
from pathlib import Path
from typing import Any

from backend.ai_providers.base import (
    BLENDER_NAME, PROMPT, PYTHON_NAME, SAID_LENGTH, TOLD, TOLD_RULES, Outcome, Provider, Task, last_words, on_path, read_events,
    says_yes, simple_choices,
)

TOOLS = "Read,Glob,Grep,Edit,Write,PowerShell"
MODELS = {
    "default": "Your account's usual model", "opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku", "fable": "Fable",
}
EFFORTS = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high", "max": "Max"}
INSIDE_CLAUDE = "CLAUDECODE"


class ClaudeCode(Provider):
    """The `claude` command line."""

    id = "claude"
    name = "Claude Code"
    not_signed_in = "Claude Code is installed but not signed in. Press Sign in in the settings, on the AI tab."
    level = TOLD
    containment = (
        "Claude Code gets rules: its file tools refuse paths outside the AI work folder, and it may run only Blender and "
        "Blender's Python. Nothing on the PC enforces what a script it runs there writes: Claude Code has no sandbox on Windows."
    )
    brief_rules = TOLD_RULES
    company = "Anthropic, or the service your Claude Code is set up with,"
    adds = "Claude Code adds your own instruction files (CLAUDE.md), memory, settings, plugins and hooks, as it does everywhere."
    adds_more = "These can hold your name, whatever the user-name switch says."
    sign_in_variables = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")
    sign_in_words = ("auth", "login")
    sign_in_help = "Sign in with your Claude account in the browser that opens."

    def find(self) -> str | None:
        """The program on the PATH, or where its installer puts it."""
        return on_path("claude.exe", Path.home() / ".local" / "bin" / "claude.exe") or on_path("claude.cmd")

    def is_signed_in(self, program: str) -> bool | None:
        """Whether Claude Code says it is signed in."""
        return says_yes(program, "auth", "status", environment=outside_claude(dict(os.environ)))

    def own_environment(self) -> dict[str, str]:
        """The user's, without what a Claude Code session gives the programs it starts."""
        return outside_claude(dict(os.environ))

    def choices(self, program: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Its names for the latest models. It has no command that lists them."""
        return simple_choices(MODELS), simple_choices(EFFORTS)

    def command(self, task: Task) -> list[str]:
        """Give the brief to the model's own session, or to a new one."""
        rules = task.rules.with_suffix(".json")
        rules.write_text(json.dumps(allowed()), encoding="utf-8")
        command = [
            task.program, "-p", task.reminder or PROMPT, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "dontAsk", "--permission-prompts", "none", "--tools", TOOLS,
            "--settings", str(rules), "--strict-mcp-config", "--no-chrome", "--disable-slash-commands",
        ]
        if task.model:
            command += ["--model", task.model]
        if task.effort:
            command += ["--effort", task.effort]
        return command + (["--resume", task.session] if task.session else [])

    def environment(self, task: Task) -> dict[str, str]:
        """As for every program, and with the PowerShell tool on, because the brief's commands are PowerShell."""
        return {**outside_claude(super().environment(task)), "CLAUDE_CODE_USE_POWERSHELL_TOOL": "1"}

    def after_refusal(self, outcome: Outcome) -> str | None:
        """Go on in the same conversation when it stopped at a refusal: it can take one refused command for a shell switched off."""
        if not outcome.refused or not outcome.session:
            return None
        return (
            f"Only this was refused: {outcome.refused[-1]}. Your shell still runs commands that start with `{PYTHON_NAME}` or "
            f"`{BLENDER_NAME}`, which for this job are Blender's own Python and Blender. Read and search with your file tools, "
            "and go on with the brief until its work is done."
        )

    def read(self, task: Task) -> Outcome:
        """The session from its first event, and its answer and refusals from the last."""
        events = read_events(task.log)
        start = next((event for event in events if event.get("subtype") == "init"), {})
        end = next((event for event in reversed(events) if event.get("type") == "result"), None)
        if end is None:
            return Outcome(start.get("session_id"), last_words(task.log))
        refused = [describe_call(call) for call in end.get("permission_denials") or []]
        said = str(end.get("result") or "")[:SAID_LENGTH].strip()
        if end.get("is_error"):
            # The conversation may be what failed, so the next job starts a new one.
            return Outcome(None, said, True, refused)
        return Outcome(start.get("session_id"), said, False, refused)


def allowed() -> dict[str, Any]:
    """What it may do without asking; everything else that would ask is refused."""
    runs = [f"PowerShell({name} *)" for name in (PYTHON_NAME, BLENDER_NAME)]
    return {"permissions": {
        "allow": ["Read(./**)", "Edit(./**)", *runs],
        "blockReadsOutsideWorkingDirectories": True,
        "blockWritesOutsideWorkingDirectories": True,
    }}


def outside_claude(environment: dict[str, str]) -> dict[str, str]:
    """Drop what a Claude Code session gives the programs it starts, for an app that was started by one."""
    if INSIDE_CLAUDE not in environment:
        return environment
    return {name: value for name, value in environment.items() if not name.startswith("CLAUDE")}


def describe_call(call: dict[str, Any]) -> str:
    """A refused call in a few words."""
    given = call.get("tool_input") or {}
    what = given.get("command") or given.get("file_path") or given.get("path") or ""
    return f"{call.get('tool_name', 'a tool')} {what}".strip()[:120]
