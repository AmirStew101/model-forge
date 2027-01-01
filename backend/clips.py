"""Describe the clips of one version: length, kind, group, loop, beats and hit windows."""
import os
import re
from typing import Any

import numpy as np

from backend.common import ForgeError
from backend.glb import Animation, Glb

# Raise this whenever what a description holds changes, so that stored descriptions are made again.
DESCRIPTION = 5
KIND_ORDER = ["full_body", "upper_body", "legs", "face", "unknown"]
DEFAULT_FPS = 24
OTHER_FPS = [30, 25, 60, 50]
MOST_BONES_LISTED = 12
STRIKE = r"(?:^|_)(?:hit|swipe|bite|strike)(?:_window)?"
HIT_START = re.compile(STRIKE + r"_start$")
HIT_END = re.compile(STRIKE + r"_end$")
# Where one word of a clip's name ends: at a separator, where a small letter meets a capital, or between a letter and
# a digit, so that numbered clips share the word before the number.
WORD_BREAK = re.compile(r"[_\-.\s|]+|(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])")
# Words in a clip's name that say it is meant to repeat. Ending on its first pose is not enough to tell: an attack
# that returns to its stance does that too.
LOOP_WORDS = frozenset({
    "idle", "idling", "loop", "looping", "cycle", "hold", "holding", "stand", "standing", "breathe", "breathing",
    "breath", "hover", "hovering", "walk", "walking", "run", "running", "jog", "jogging", "sprint", "sprinting",
    "strafe", "strafing", "crawl", "crawling", "fly", "flying", "swim", "swimming",
})
# How far a clip may end from where it began and still count as ending there.
LOOP_DEGREES = 0.5
LOOP_SHIFT = 0.001


def describe_clips(glb: Glb, events: dict[str, Any]) -> dict[str, Any]:
    """Return the frame rate and every clip in its lasting order, numbered from 1."""
    fps = events.get("fps") or guess_fps(glb)
    described = events.get("clips", {})
    tells_loops = any("loop" in entry for entry in described.values())
    clips = []
    for animation in glb.animations:
        entry = described.get(animation.name)
        # A file that says of any clip whether it loops means "no" where an entry leaves it out.
        loop = bool(entry.get("loop")) if tells_loops and entry is not None else None
        clips.append(describe_clip(glb, animation, entry or {}, fps, loop))
    group_clips([clip for clip in clips if clip["kind"] == "unknown"])
    clips.sort(key=list_order)
    for number, clip in enumerate(clips, start=1):
        clip["index"] = number
    return {"fps": fps, "clips": clips}


def describe_clip(
    glb: Glb,
    animation: Animation,
    info: dict[str, Any],
    fps: float,
    loop: bool | None,
) -> dict[str, Any]:
    """Describe one clip from its animation and its entry in the events file.

    `loop` is what the events file says about looping, which wins. When it is None, a clip loops when its name says so
    and it ends on the pose it starts on.
    """
    kind = info.get("kind")
    if kind not in KIND_ORDER:
        kind = "unknown"
    frames = info.get("last_frame")
    if frames is None:
        frames = round(animation.duration * fps)
    nodes = list(dict.fromkeys(channel.node for channel in animation.channels))
    beats = read_beats(info, fps)
    hits = [beat["time"] for beat in beats if beat["type"] in ("hit_start", "shot")]
    if loop is None:
        named_to_repeat = not LOOP_WORDS.isdisjoint(split_name(animation.name))
        loop = named_to_repeat and returns_to_start(glb, animation)
    return {
        "index": 0,
        "name": animation.name,
        "kind": kind,
        "group": None,
        "duration": round(animation.duration, 3),
        "frames": frames,
        "loop": loop,
        "beats": beats,
        "hit_windows": pair_hits(beats, frames),
        "first_hit": min(hits, default=None),
        "tracks": len(animation.channels),
        "bones_keyed": nodes if len(nodes) <= MOST_BONES_LISTED else None,
    }


def returns_to_start(glb: Glb, animation: Animation) -> bool:
    """Whether a clip that takes any time leaves everything it moves where it began."""
    if animation.duration <= 0:
        return False
    try:
        return all(is_same_value(channel.path, *glb.ends(channel)) for channel in animation.channels)
    except ForgeError:
        # Keys the reader cannot read say nothing, and must not keep the model from being described.
        return False


def is_same_value(path: str, first: np.ndarray, last: np.ndarray) -> bool:
    """Whether two values of one animated property are too close to tell apart."""
    if path == "rotation":
        # Two quaternions an angle apart have a dot product of the cosine of half of it; the sign does not matter.
        lengths = np.linalg.norm(first) * np.linalg.norm(last)
        return bool(abs(np.vdot(first, last)) >= np.cos(np.radians(LOOP_DEGREES / 2)) * lengths)
    if path == "translation":
        return bool(np.linalg.norm(last - first) <= LOOP_SHIFT)
    return bool(np.abs(last - first).max(initial=0.0) <= LOOP_SHIFT)


def group_clips(clips: list[dict[str, Any]]) -> None:
    """Give a heading to those of these clips whose names start alike, past the start that all of them share.

    A heading that would start with a number takes the shared word before it too, which says what is numbered.
    """
    names = [split_name(clip["name"]) for clip in clips]
    shared_by_all = len(os.path.commonprefix(names))
    families: dict[str, list[tuple[dict[str, Any], list[str]]]] = {}
    for clip, words in zip(clips, names):
        rest = words[shared_by_all:]
        if rest:
            families.setdefault(rest[0], []).append((clip, rest))
    for members in families.values():
        if len(members) > 1:
            start = os.path.commonprefix([rest for _clip, rest in members])
            if start[0].isdigit():
                start = names[0][:shared_by_all][-1:] + start
            heading = " ".join(start).capitalize()
            for clip, _rest in members:
                clip["group"] = heading


def split_name(name: str) -> list[str]:
    """The words of a clip's name, in small letters so that names written differently still match."""
    return [word.lower() for word in WORD_BREAK.split(name) if word]


def list_order(clip: dict[str, Any]) -> tuple[int, bool, str, str]:
    """Where a clip is listed: by kind, then under its heading, then with neither; within each, by name."""
    return (KIND_ORDER.index(clip["kind"]), clip["group"] is None, clip["group"] or "", clip["name"])


def read_beats(info: dict[str, Any], fps: float) -> list[dict[str, Any]]:
    """List a clip's markers and events in frame order."""
    beats = [make_beat(entry["frame"], entry["label"], "marker", fps) for entry in info.get("markers", [])]
    for entry in info.get("events", []):
        beats.append(make_beat(entry["frame"], entry["event"], beat_type(entry["event"]), fps))
    beats.sort(key=lambda beat: beat["frame"])
    return beats


def make_beat(frame: float, label: str, kind: str, fps: float) -> dict[str, Any]:
    """One beat of the timeline."""
    return {"frame": frame, "time": round(frame / fps, 3), "label": label, "type": kind}


def beat_type(event: str) -> str:
    """Sort an event's name into one of the timeline's types."""
    if HIT_START.search(event):
        return "hit_start"
    if HIT_END.search(event):
        return "hit_end"
    if event.startswith("gun_fire") or event == "stream_start":
        return "shot"
    if event == "footfall":
        return "footfall"
    if event in ("gun_vanish", "gun_appear"):
        return "gun"
    return "event"


def pair_hits(beats: list[dict[str, Any]], last_frame: float) -> list[list[float]]:
    """The first and last frame of every hit window; one never closed runs to the clip's last frame."""
    return [[start["frame"], end["frame"] if end else last_frame] for start, end in match_hits(beats)]


def match_hits(beats: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    """Pair each hit start with the next free end of the same name, or with None."""
    ends = [beat for beat in beats if beat["type"] == "hit_end"]
    pairs = []
    for start in beats:
        if start["type"] != "hit_start":
            continue
        end_label = start["label"].removesuffix("_start") + "_end"
        match = next((end for end in ends if end["label"] == end_label and end["frame"] >= start["frame"]), None)
        if match is not None:
            ends.remove(match)
        pairs.append((start, match))
    return pairs


def guess_fps(glb: Glb) -> int:
    """Find the frame rate the keys were made at; 24 unless they clearly fit another."""
    accessors = {channel.times for animation in glb.animations for channel in animation.channels}
    if not accessors:
        return DEFAULT_FPS
    times = np.unique(np.concatenate([glb.read(accessor).ravel() for accessor in accessors]))
    if share_on_frames(times, DEFAULT_FPS) >= 0.9:
        return DEFAULT_FPS
    for fps in OTHER_FPS:
        if share_on_frames(times, fps) >= 0.98:
            return fps
    return DEFAULT_FPS


def share_on_frames(times: np.ndarray, fps: int) -> float:
    """The share of key times that fall on whole frames at this rate."""
    frames = times * fps
    return float(np.mean(np.abs(frames - np.round(frames)) < 0.02))
