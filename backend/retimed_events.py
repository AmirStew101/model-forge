"""Put a clip's events entry through a time map."""
import copy
import re
from collections.abc import Iterator
from typing import Any

from backend.clip_events import beat_frames, first_hit
from backend.clips import match_hits, read_beats
from backend.time_map import TimeMap

# Whole numbers that are no frame of this clip: rates, counts, lengths, frames of another clip, and what a game's call
# is given.
NOT_FRAMES = re.compile(
    r"arguments|hz|fps|pose|strike|index|count|number|id|samples|(target|from|to)_.*|.*(metres|seconds|blend).*|.*_m"
)
SHORTEST_TABLE = 3


def retime_entry(
    old: dict[str, Any],
    time_map: TimeMap,
    fps: float,
    last: float,
    end: float,
) -> tuple[dict[str, Any], list[str]]:
    """Return a clip's entry with every frame moved, and what the user should know.

    `last` is the clip's last frame before the retime, for an entry that does not say it. `end` is when the clip ends
    after it, in seconds.
    """
    last = last if old.get("last_frame") is None else old["last_frame"]
    new = move_frames(copy.deepcopy(old), "", time_map, last)
    remarks = open_closed_windows(old, new, time_map.whole(last))
    if "duration_seconds" in old:
        new["duration_seconds"] = round(end, 6)
    tell, was = new.get("tell"), old.get("tell")
    if isinstance(tell, dict) and {"start", "first_hit", "seconds"} <= tell.keys():
        if abs(was["seconds"] - (was["first_hit"] - was["start"]) / fps) < 0.001:
            tell["seconds"] = round((tell["first_hit"] - tell["start"]) / fps, 4)
    broken = [name for name, table in frame_tables(new) if not is_every_frame(table)]
    was_whole = {name for name, table in frame_tables(old) if is_every_frame(table)}
    broken = [name for name in broken if name in was_whole]
    if broken:
        remarks.append(f"The clip's frame by frame tables no longer hold every frame and must be made again: {', '.join(broken)}.")
    return new, remarks


def move_frames(value: Any, name: str, time_map: TimeMap, last: float) -> Any:
    """Move every frame inside a value from the events file; `name` is the key it stood under."""
    if NOT_FRAMES.fullmatch(name):
        return value
    if isinstance(value, dict):
        return {key: move_frames(inner, key, time_map, last) for key, inner in value.items()}
    if name == "hit_frames" and isinstance(value, list) and value and all(type(frame) is int for frame in value):
        return move_hit_frames(value, time_map)
    if isinstance(value, list):
        return [move_frames(inner, name, time_map, last) for inner in value]
    if type(value) is int and 0 <= value <= last:
        return time_map.whole(value)
    if type(value) is float and name == "last_frame":
        return time_map.whole(value) if value.is_integer() else round(time_map.frame(value), 4)
    # The last frame is a rounded one, so the clip may end up to half a frame after it.
    if type(value) is float and name.startswith("frame") and 0 <= value <= last + 0.5:
        return round(time_map.frame(value), 4)
    return value


def move_hit_frames(frames: list[int], time_map: TimeMap) -> list[int]:
    """Move a list of every frame that hits: each unbroken run stays unbroken in its new place."""
    moved: list[int] = []
    start = frames[0]
    for place, frame in enumerate(frames):
        if place + 1 < len(frames) and frames[place + 1] == frame + 1:
            continue
        first = time_map.whole(start)
        moved.extend(range(first, max(first + 1, time_map.whole(frame + 1))))
        start = frames[place + 1] if place + 1 < len(frames) else 0
    return moved


def hit_events(entry: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """The start and end events of every hit window that has both."""
    beats = []
    for event in entry.get("events", []):
        beats += [{**beat, "event": event} for beat in read_beats({"events": [event]}, 1)]
    beats.sort(key=lambda beat: beat["frame"])
    return [(start["event"], end["event"]) for start, end in match_hits(beats) if end is not None]


def open_closed_windows(old: dict[str, Any], new: dict[str, Any], last: int) -> list[str]:
    """Keep a hit window that closed to nothing one frame long, and say so."""
    places = {id(event): place for place, event in enumerate(old.get("events", []))}
    kept = 0
    for start, end in hit_events(old):
        first, second = new["events"][places[id(start)]], new["events"][places[id(end)]]
        if start["frame"] < end["frame"] and second["frame"] <= first["frame"]:
            second["frame"] = min(first["frame"] + 1, last)
            first["frame"] = second["frame"] - 1
            kept += 1
    if kept == 0:
        return []
    what = "A hit window" if kept == 1 else f"{kept} hit windows"
    return [f"{what} would have closed to nothing and was kept one frame long."]


def frame_tables(value: Any, name: str = "") -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """The tables in an entry, other than events and markers, that have a row for each of several frames."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key not in ("events", "markers"):
                yield from frame_tables(inner, f"{name}.{key}" if name else key)
    elif isinstance(value, list) and len(value) >= SHORTEST_TABLE:
        if all(isinstance(row, dict) and type(row.get("frame")) is int for row in value):
            yield name, value


def is_every_frame(table: list[dict[str, Any]]) -> bool:
    """Whether a table's rows are one frame apart."""
    return all(after["frame"] - before["frame"] == 1 for before, after in zip(table, table[1:]))


def pointing_clips(clips: dict[str, Any], clip: str, time_map: TimeMap) -> list[str]:
    """The other clips whose entries name a frame of this clip that has moved."""
    found = []
    for name, entry in clips.items():
        pointers = [(event.get("target_clip"), event.get("target_frame")) for event in entry.get("events", [])]
        pointers += [(entry.get(f"{side}_clip"), entry.get(f"{side}_frame")) for side in ("from", "to")]
        if name != clip and any(at == clip and type(frame) is int and time_map.whole(frame) != frame for at, frame in pointers):
            found.append(name)
    return sorted(found)


def describe_retime(entry: dict[str, Any], time_map: TimeMap, fps: float, last: float) -> str:
    """Say in one line what a retime moves: the anchored beats, the first hit and the clip's length."""
    beats = beat_frames(entry, fps)
    hit = first_hit(beats)
    parts = []
    for old, new in time_map.anchors:
        if old == new or old >= last or old == hit:
            continue
        labels = [label for (kind, label, _number), frame in beats.items() if frame == old and kind == "marker"]
        labels += [label for (_kind, label, _number), frame in beats.items() if frame == old]
        parts.append(f"{labels[0].rstrip('.').replace('_', ' ') if labels else 'frame'} {old} to {new}")
    if hit is not None and time_map.whole(hit) != hit:
        parts.append(f"first hit {hit:g} to {time_map.whole(hit)}")
    if time_map.whole(last) != last:
        parts.append(f"clip {last:g} to {time_map.whole(last)} frames")
    text = "; ".join(parts)
    return text[:1].upper() + text[1:]
