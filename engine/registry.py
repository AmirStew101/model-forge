"""The table of commands the worker answers, and how one is run from a request."""

import inspect
from collections.abc import Callable
from typing import Any


class CommandError(Exception):
    """A failure the caller can act on. Its text is sent back as is, so it is always a plain sentence."""


# Every command by the name used in a request, for example COMMANDS["retime"].
COMMANDS: dict[str, Callable[..., Any]] = {}


def command(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register the decorated function as the command `name`. Its parameters are the request's args."""

    def register(function: Callable[..., Any]) -> Callable[..., Any]:
        """Keep the function in the table and hand it back unchanged."""
        COMMANDS[name] = function
        return function

    return register


def run_command(name: Any, args: Any) -> Any:
    """Run one command and return its result, refusing unknown names and arguments before anything is touched."""
    function = COMMANDS.get(name) if isinstance(name, str) else None
    if function is None:
        raise CommandError(f"There is no command named {name!r}. The commands are: {', '.join(sorted(COMMANDS))}.")
    if not isinstance(args, dict):
        raise CommandError("The args of a command must be an object.")
    try:
        inspect.signature(function).bind(**args)
    except TypeError as error:
        raise CommandError(f"The arguments of {name} are wrong: {error}.") from error
    return function(**args)


def number(value: Any, label: str) -> float:
    """Return a finite number from a request value, or refuse it by its label."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or abs(value) >= 1e6 or value != value:
        raise CommandError(f"{label} must be a number, not {value!r}.")
    return float(value)


def vector(value: Any, size: int, label: str) -> list[float]:
    """Return a list of `size` numbers from a request value, or refuse it by its label."""
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise CommandError(f"{label} must be a list of {size} numbers.")
    return [number(item, label) for item in value]
