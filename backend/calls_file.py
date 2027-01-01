"""Read a game's calls file as events.

A calls file is what a game's import script may read to put method calls on clips: an object of clips, each with
`{"moments": [[frame, name, [arguments]], ...]}`. Keys of the game's own, in a row or beside the rows, are left out.
"""
import math
from typing import Any

from backend.common import ForgeError

BAD_MOMENT = "In the calls file, {row} has a moment that is not a frame, a name and a list of arguments."


def is_calls_file(value: Any) -> bool:
    """Whether what was read from a JSON file has the shape of a calls file, and not that of an events file."""
    if not isinstance(value, dict) or (isinstance(value.get("clips"), dict) and not is_row(value["clips"])):
        return False
    return any(is_row(row) for row in value.values())


def is_row(value: Any) -> bool:
    """Whether a value of a calls file is a clip's row, and not a key of the game's own."""
    return isinstance(value, dict) and isinstance(value.get("moments"), list)


def calls_as_events(calls: dict[str, Any]) -> dict[str, Any]:
    """Put a calls file in the form of an events file, under the names its rows have."""
    clips = {}
    for row, entry in calls.items():
        if is_row(entry):
            clips[row] = {"events": [read_moment(row, moment) for moment in entry["moments"]]}
    return {"clips": clips}


def read_moment(row: str, moment: Any) -> dict[str, Any]:
    """One moment of a row as an event; one without arguments has an empty list of them."""
    if not isinstance(moment, list) or len(moment) not in (2, 3):
        raise ForgeError(BAD_MOMENT.format(row=row))
    frame, name, arguments = moment if len(moment) == 3 else [*moment, []]
    is_frame = type(frame) in (int, float) and math.isfinite(frame)
    if not is_frame or not isinstance(name, str) or not isinstance(arguments, list):
        raise ForgeError(BAD_MOMENT.format(row=row))
    return {"frame": frame, "event": name, "arguments": arguments}


def match_clips(events: dict[str, Any], names: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Put each row under the clip it belongs to, and return the events with the sorted names of the rows that fit none.

    A row belongs to the clip of its own name, or else to the one clip that has its name once every "." in the clip's
    name is written "_", as an engine's importer may rename it.

    A clip without a row gets an entry with no events: a calls file lists only the clips that have calls, so what it
    leaves out is not missing.
    """
    rows = events["clips"]
    renamed: dict[str, list[str]] = {}
    for name in names:
        if name not in rows:
            renamed.setdefault(name.replace(".", "_"), []).append(name)
    found, unmatched = {}, []
    for row, entry in rows.items():
        fitting = [row] if row in names else renamed.get(row, [])
        if len(fitting) == 1:
            found[fitting[0]] = entry
        else:
            unmatched.append(row)
    return {**events, "clips": {name: found.get(name, {"events": []}) for name in names}}, sorted(unmatched)
