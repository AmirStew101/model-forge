"""Describe the clips of one version: length, kind, beats and hit windows."""
import re
from typing import Any

import numpy as np

from backend.glb import Animation, Glb

KIND_ORDER = ["full_body", "upper_body", "legs", "face", "unknown"]
DEFAULT_FPS = 24
OTHER_FPS = [30, 25, 60, 50]
MOST_BONES_LISTED = 12
STRIKE = r"(?:^|_)(?:hit|swipe|bite|strike)(?:_window)?"
HIT_START = re.compile(STRIKE + r"_start$")
HIT_END = re.compile(STRIKE + r"_end$")


def describe_clips(glb: Glb, events: dict[str, Any]) -> dict[str, Any]:
    """Return the frame rate and every clip in its lasting order, numbered from 1."""
    fps = events.get("fps") or guess_fps(glb)
    described = events.get("clips", {})
    clips = [describe_clip(animation, described.get(animation.name, {}), fps) for animation in glb.animations]
    clips.sort(key=lambda clip: (KIND_ORDER.index(clip["kind"]), clip["name"]))
    for number, clip in enumerate(clips, start=1):
        clip["index"] = number
    return {"fps": fps, "clips": clips}


def describe_clip(animation: Animation, info: dict[str, Any], fps: float) -> dict[str, Any]:
    """Describe one clip from its animation and its entry in the events file."""
    kind = info.get("kind")
    if kind not in KIND_ORDER:
        kind = "unknown"
    frames = info.get("last_frame")
    if frames is None:
        frames = round(animation.duration * fps)
    nodes = list(dict.fromkeys(channel.node for channel in animation.channels))
    beats = read_beats(info, fps)
    hits = [beat["time"] for beat in beats if beat["type"] in ("hit_start", "shot")]
    return {
        "index": 0,
        "name": animation.name,
        "kind": kind,
        "duration": round(animation.duration, 3),
        "frames": frames,
        "loop": bool(info.get("loop", False)),
        "beats": beats,
        "hit_windows": pair_hits(beats, frames),
        "first_hit": min(hits, default=None),
        "tracks": len(animation.channels),
        "bones_keyed": nodes if len(nodes) <= MOST_BONES_LISTED else None,
    }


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
