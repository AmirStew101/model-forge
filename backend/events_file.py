"""Read the file that says what happens in each clip: an events file, or a game's calls file as one."""
import math
from pathlib import Path
from typing import Any

from backend.calls_file import calls_as_events, is_calls_file
from backend.common import ForgeError, read_json

# What a clip's entry lists, and the key that names each of its rows.
LISTS = (("events", "event"), ("markers", "label"))


def read_events(path: Path) -> dict[str, Any]:
    """Read an events file, checking that it describes clips; a game's calls file is read as one."""
    return read_either(path)[0]


def read_either(path: Path) -> tuple[dict[str, Any], bool]:
    """Read an events file or a game's calls file as events, and say whether it was a calls file."""
    try:
        events = read_json(path)
    except (ValueError, OSError, RecursionError) as error:
        raise ForgeError(f"The events file {path} cannot be read as JSON.") from error
    if is_calls_file(events):
        return calls_as_events(events), True
    if not isinstance(events, dict) or not isinstance(events.get("clips"), dict):
        raise ForgeError(f"The events file {path} has no list of clips.")
    problem = problem_in(events)
    if problem:
        raise ForgeError(f"The events file {path} cannot be used: {problem}")
    return events, False


def is_readable(path: Path) -> bool:
    """Whether a file can be read as events or as calls."""
    try:
        read_either(path)
    except ForgeError:
        return False
    return True


def holds_calls(path: Path) -> bool:
    """Whether there is a game's calls file at a path; an error when what is there cannot be read, and so may be one."""
    try:
        return is_calls_file(read_json(path))
    except (ValueError, OSError, RecursionError) as error:
        raise ForgeError(
            f"{path} cannot be read as JSON now, so it may hold a game's calls. Try again in a moment, or choose another"
            " place for the events file."
        ) from error


def problem_in(events: dict[str, Any]) -> str | None:
    """Why the clips of an events file cannot be described, in a sentence; None when they can."""
    if events.get("fps") and not (is_number(events["fps"]) and events["fps"] > 0):
        return "its fps is not a number above 0."
    for clip, entry in events["clips"].items():
        if not isinstance(entry, dict):
            return f"its entry for {clip} is not an object."
        if entry.get("last_frame") is not None and not is_number(entry["last_frame"]):
            return f"the last_frame of {clip} is not a number."
        for listed, name in LISTS:
            rows = entry.get(listed, [])
            if not isinstance(rows, list) or not all(is_row(row, name) for row in rows):
                return f"the {listed} of {clip} are not a list in which each has a frame and its {name}."
    return None


def is_row(row: Any, name: str) -> bool:
    """Whether one of a clip's events or markers has its frame and its name."""
    return isinstance(row, dict) and is_number(row.get("frame")) and isinstance(row.get(name), str)


def is_number(value: Any) -> bool:
    """Whether a value from JSON is a plain number."""
    return type(value) in (int, float) and math.isfinite(value)
