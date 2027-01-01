"""Keep a clip's events in step with an AI edit: take the AI's corrected entry, or mark the old one's new length."""
import copy
import json
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from backend.clips import read_beats
from backend.common import ForgeError, write_json

GIVEN = "before_events_clip.json"
RETURNED = "events_clip.json"
LONGEST_FILE = 5_000_000
FRAME_LISTS = ("hit_frames", "fire_frames")
LEFT_BEHIND = "The clip's length changed; its beats and hit windows were left at their old frames."

Beat = tuple[str, str, int]


def follow_events(
    events: dict[str, Any],
    clip: str,
    fps: float,
    returned: Path,
    end: float,
    length_changed: bool,
    out: Path,
) -> list[str]:
    """Write the new version's events file, in which only the clip's own entry can differ, and say what changed.

    `end` is when the clip now ends, in seconds. An entry that cannot be used is left out and the reason given.
    """
    old = events["clips"][clip]
    entry, remarks = old, []
    if returned.is_file():
        try:
            entry = read_entry(returned, old, end * fps, end)
        except ForgeError as error:
            remarks.append(f"The AI's events for the clip were not used: {error.message}")
    if entry != old:
        remarks.append(describe_change(old, entry, fps))
    elif length_changed:
        entry = {**copy.deepcopy(old), "duration_seconds": round(end, 6), "last_frame": whole(end * fps)}
        remarks.append(LEFT_BEHIND)
    write_json(out, {**events, "clips": {**events["clips"], clip: entry}})
    return remarks


def whole(frame: float) -> float:
    """A frame as a whole number when it is one but for rounding."""
    near = round(frame)
    return near if abs(frame - near) < 0.01 else round(frame, 3)


def is_number(value: object) -> bool:
    """Whether a value read from JSON is a plain number."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def refuse_constant(name: str) -> None:
    """Refuse NaN and Infinity, which are not JSON."""
    raise ValueError(name)


def read_entry(path: Path, old: dict[str, Any], last: float, end: float) -> dict[str, Any]:
    """Read the AI's entry and check that it is this clip's, complete, and inside the clip's new length."""
    if path.stat().st_size > LONGEST_FILE:
        raise ForgeError("the file is too large.")
    try:
        entry = json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=refuse_constant)
    except (ValueError, RecursionError) as error:
        raise ForgeError("the file is not JSON.") from error
    if not isinstance(entry, dict):
        raise ForgeError("the file does not hold one entry.")
    missing = [key for key in old if key not in entry]
    if missing:
        raise ForgeError(f"it lacks {', '.join(missing)}, which the clip's entry had.")
    if entry.get("kind") != old.get("kind"):
        raise ForgeError(f"it is for a {entry.get('kind')} clip, and this one is {old.get('kind')}.")
    check_length(entry, last, end)
    check_beats(entry)
    for frame in frames_in(entry):
        if not is_number(frame) or not 0 <= frame <= last + 0.01:
            raise ForgeError(f"frame {frame} is not inside the clip, which ends at frame {whole(last):g}.")
    return entry


def check_length(entry: dict[str, Any], last: float, end: float) -> None:
    """Refuse an entry whose last frame or duration is not the clip's."""
    stated = entry.get("last_frame", last)
    if not is_number(stated) or abs(stated - last) > 0.5:
        raise ForgeError(f"it says the clip ends at frame {stated}, and it ends at frame {whole(last):g}.")
    seconds = entry.get("duration_seconds", end)
    if not is_number(seconds) or abs(seconds - end) > 0.02:
        raise ForgeError(f"it says the clip lasts {seconds} s, and it lasts {end:.3f} s.")


def check_beats(entry: dict[str, Any]) -> None:
    """Refuse an entry whose events or markers do not each have a name and a frame."""
    for listed, name in (("events", "event"), ("markers", "label")):
        beats = entry.get(listed, [])
        if not isinstance(beats, list):
            raise ForgeError(f"its {listed} are not a list.")
        for beat in beats:
            if not isinstance(beat, dict) or not isinstance(beat.get(name), str) or "frame" not in beat:
                raise ForgeError(f"one of its {listed} has no name or no frame.")


def frames_in(value: Any) -> Iterator[Any]:
    """Every frame of this clip that an entry names, at any depth. An event's arguments are the game's own, not frames."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key == "frame":
                yield inner
            elif key in FRAME_LISTS and isinstance(inner, list):
                yield from inner
            elif key != "arguments":
                yield from frames_in(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from frames_in(inner)


def beat_frames(entry: dict[str, Any], fps: float) -> dict[Beat, float]:
    """The frame of every beat, by its type, its label and which of its name it is."""
    found: dict[Beat, float] = {}
    for beat in read_beats(entry, fps):
        number = 0
        while (beat["type"], beat["label"], number) in found:
            number += 1
        found[(beat["type"], beat["label"], number)] = beat["frame"]
    return found


def first_hit(beats: dict[Beat, float]) -> float | None:
    """The frame of the earliest hit or shot."""
    return min((frame for (kind, _label, _number), frame in beats.items() if kind in ("hit_start", "shot")), default=None)


def counted(number: int, what: str) -> str:
    """A number of things in words, for example "1 beat" or "3 beats"."""
    return f"{number} {what}" if number == 1 else f"{number} {what}s"


def describe_change(old: dict[str, Any], new: dict[str, Any], fps: float) -> str:
    """Say in one sentence what moved between two entries of a clip."""
    before, after = beat_frames(old, fps), beat_frames(new, fps)
    was, now = first_hit(before), first_hit(after)
    parts = []
    if was is not None and now is not None and was != now:
        parts.append(f"first hit moved from frame {was:g} to frame {now:g}")
    moved = sum(before[beat] != after[beat] for beat in before.keys() & after.keys())
    if moved:
        parts.append(f"{counted(moved, 'beat')} moved in all" if parts else f"{counted(moved, 'beat')} moved")
    for beats, word in ((after.keys() - before.keys(), "added"), (before.keys() - after.keys(), "removed")):
        if beats:
            parts.append(f"{counted(len(beats), 'beat')} {word}")
    if new.get("last_frame") != old.get("last_frame"):
        parts.append(f"the clip now ends at frame {new['last_frame']:g}")
    text = "; ".join(parts) or "the clip's events were updated"
    return f"{text[0].upper()}{text[1:]}."
