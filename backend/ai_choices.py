"""Which AI programs are on this PC, whether they are signed in, and which models and efforts they take."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.ai_providers import PROVIDERS
from backend.ai_providers.base import CONTAINMENT_TITLES
from backend.ai_providers.custom import program_of
from backend.ai_setup import steps_of, trust_setting

KEPT_SECONDS = 3600


@dataclass
class State:
    """What is known about one program."""

    program: str | None = None
    is_signed_in: bool | None = None
    models: list[dict[str, Any]] = field(default_factory=list)
    efforts: list[dict[str, Any]] = field(default_factory=list)


def look_at(provider_id: str, given: str) -> State:
    """Find a program, or take the one the user gave, and ask it what it says about itself."""
    provider = PROVIDERS[provider_id]
    if provider.has_command:
        return State(program_of(given))
    program = given or provider.find()
    if not program or not Path(program).is_file():
        return State()
    try:
        models, efforts = provider.choices(program)
    except (KeyError, TypeError, AttributeError):
        models, efforts = [], []
    return State(program, provider.is_signed_in(program), models, efforts)


class AiChoices:
    """What the programs answered, asked once an hour at most."""

    def __init__(self) -> None:
        """Start with nothing asked."""
        self._lock = threading.Lock()
        self._states: dict[str, State] = {}
        self._given: dict[str, str] = {}
        self._asked = 0.0

    def forget(self) -> None:
        """Ask again the next time something is wanted."""
        with self._lock:
            self._states = {}

    def look_again_at(self, provider_id: str) -> None:
        """Ask one program again now, because the user may just have installed it or signed in."""
        with self._lock:
            if provider_id in self._states:
                self._states[provider_id] = look_at(provider_id, self._given.get(provider_id, ""))

    def states(self, given: dict[str, str]) -> dict[str, State]:
        """Every provider's state. `given` holds the programs and the command that the user set."""
        with self._lock:
            if self._given != given or time.monotonic() - self._asked > KEPT_SECONDS:
                self._states = {}
            if not self._states:
                with ThreadPoolExecutor(len(PROVIDERS)) as pool:
                    found = pool.map(lambda name: look_at(name, given.get(name, "")), PROVIDERS)
                    self._states = dict(zip(PROVIDERS, found))
                self._given, self._asked = dict(given), time.monotonic()
            return self._states


def usual_model(state: State) -> str:
    """The model a program puts first, or nothing when it is not there."""
    return state.models[0]["value"] if state.models else ""


def usual_effort(state: State, model: str) -> str:
    """The effort a program gives a model by itself, or nothing when it does not say."""
    return next((entry.get("usual_effort", "") for entry in state.models if entry["value"] == model), "")


def efforts_of(state: State, model: str) -> list[dict[str, Any]]:
    """The efforts a model takes; every known one for a model that is not listed or does not say."""
    taken = next((entry.get("efforts") for entry in state.models if entry["value"] == model), None)
    return [effort for effort in state.efforts if not taken or effort["value"] in taken]


def problem_of(provider_id: str, state: State, values: dict[str, Any]) -> str | None:
    """Why a provider cannot be used, or None. `values` are the settings, for the switch that lets one trust its folder."""
    provider = PROVIDERS[provider_id]
    if state.program is None:
        if provider.has_command:
            return "The custom command is empty, or its program was not found. Write it in the settings, on the AI tab."
        return f"{provider.name} was not found on this PC. If it is installed, choose its program in the settings, on the AI tab."
    if state.is_signed_in is False:
        return provider.not_signed_in
    if provider.trust_variable and not values[trust_setting(provider.id)]:
        return f"{provider.name} works only in a folder it trusts. Turn on \"Trust the AI work folder\" in the settings, on the AI tab."
    return None


def describe(provider_id: str, state: State, values: dict[str, Any]) -> dict[str, Any]:
    """A provider as the page shows it. `values` are the settings, for the steps that are switches."""
    provider = PROVIDERS[provider_id]
    return {
        "id": provider.id,
        "name": provider.name,
        "found": state.program is not None,
        "program": state.program or "",
        "signed_in": state.is_signed_in,
        "problem": problem_of(provider_id, state, values),
        "containment": {"level": provider.level, "title": CONTAINMENT_TITLES[provider.level], "text": provider.containment},
        "company": provider.company.rstrip(","),
        "sends": provider.sends,
        "adds": f"{provider.adds} {provider.adds_more}".strip(),
        "notice": provider.notice,
        "not_proven": provider.not_proven,
        "steps": steps_of(provider, state.program, state.is_signed_in, values),
        "rows": {
            "program": provider.has_program, "model": True, "effort": provider.has_effort, "command": provider.has_command,
        },
    }
