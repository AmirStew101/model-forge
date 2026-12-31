"""What an installed AI program still needs before it can work, as steps the page shows with a control each.

The page never has to send the user to a console of their own: a step opens the program's own sign-in in a console
window, or is a switch. Getting a program that is not on the PC is not the app's business. `step` below gives the shape
the page gets.
"""
import subprocess
from pathlib import Path
from typing import Any

from backend.ai_providers import PROVIDERS
from backend.ai_providers.base import Provider
from backend.common import LOGS, ForgeError

DONE, NEEDED, UNKNOWN = "done", "needed", "unknown"
SIGN_IN, TRUST = "sign_in", "trust"
LAST_LINES = ("echo.", "echo This window can be closed now.")


def trust_setting(provider_id: str) -> str:
    """The on/off setting that lets a program trust the AI work folder."""
    return f"ai.{provider_id}.trust_folder"


def step(name: str, title: str, state: str, text: str, action: dict[str, str]) -> dict[str, Any]:
    """One step as the page shows it. `action` is {kind: "run", label} for a button or {kind: "switch", setting}."""
    return {"id": name, "title": title, "state": state, "text": text, "action": action}


def steps_of(provider: Provider, program: str | None, is_signed_in: bool | None, values: dict[str, Any]) -> list[dict[str, Any]]:
    """An installed program's steps in order: sign in to it, let it trust the work folder. One that is not there has none."""
    if not program or provider.has_command:
        return []
    steps = []
    if provider.sign_in_words is not None:
        steps.append(sign_in_step(provider, is_signed_in))
    if provider.trust_variable:
        steps.append(trust_step(provider, bool(values[trust_setting(provider.id)])))
    return steps


def sign_in_step(provider: Provider, is_signed_in: bool | None) -> dict[str, Any]:
    """Whether it is signed in, as far as it says, and the window that signs in."""
    if is_signed_in:
        return step(SIGN_IN, "Sign in", DONE, "Signed in.", {"kind": "run", "label": "Sign in again"})
    opens = f"Opens a console window with its own sign-in. {provider.sign_in_help}"
    if is_signed_in is None:
        return step(SIGN_IN, "Sign in", UNKNOWN, f"It does not say whether it is signed in. {opens}", {"kind": "run", "label": "Sign in"})
    return step(SIGN_IN, "Sign in", NEEDED, opens, {"kind": "run", "label": "Sign in"})


def trust_step(provider: Provider, is_trusted: bool) -> dict[str, Any]:
    """The switch that lets it trust the AI work folder, which is the user's to turn on."""
    action = {"kind": "switch", "setting": trust_setting(provider.id)}
    if is_trusted:
        return step(TRUST, "Trust the AI work folder", DONE, "It trusts the AI work folder, in Model Forge's jobs only.", action)
    text = (
        f"{provider.name} works only in a folder it trusts. Turn this on to let it trust the AI work folder, in Model Forge's "
        "jobs only. It then loads any settings files it finds there."
    )
    return step(TRUST, "Trust the AI work folder", NEEDED, text, action)


def do_step(provider_id: str, step_id: str, program: str | None, values: dict[str, Any]) -> str:
    """Open the window of a step that is a button, and say what opened and what to do there."""
    provider = PROVIDERS.get(provider_id)
    if provider is None or provider.has_command:
        raise ForgeError(f"There is no AI program called {provider_id} to set up.", 404)
    if step_id == TRUST and provider.trust_variable:
        raise ForgeError("That step is a switch, not a button.", 409)
    if step_id != SIGN_IN or provider.sign_in_words is None:
        raise ForgeError(f"{provider.name} has no such step.", 404)
    if not program:
        raise ForgeError(f"{provider.name} was not found on this PC.", 409)
    return sign_in(provider, program, values)


def sign_in(provider: Provider, program: str, values: dict[str, Any]) -> str:
    """Start its own sign-in in a console window. One that needs a trusted folder starts in the AI work folder."""
    folder = Path.home()
    environment = provider.own_environment()
    if provider.trust_variable:
        folder = Path(values["ai_workspace_root"])
        folder.mkdir(parents=True, exist_ok=True)
        if values[trust_setting(provider.id)]:
            environment[provider.trust_variable] = "true"
    line = "call " + subprocess.list2cmdline([program, *provider.sign_in_words])
    open_console(f"sign_in_{provider.id}", (line,), folder, environment)
    return f"A console window opened. {provider.sign_in_help}"


def open_console(name: str, lines: tuple[str, ...], folder: Path, environment: dict[str, str]) -> None:
    """Run some command lines in a console window of their own, which stays open so that the user sees how it went."""
    LOGS.mkdir(parents=True, exist_ok=True)
    script = LOGS / f"{name}.cmd"
    script.write_text("\n".join(("@echo off", *lines, *LAST_LINES)) + "\n", encoding="utf-8")
    subprocess.Popen(
        f'cmd.exe /k "{script}"', cwd=folder, env=environment, creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
