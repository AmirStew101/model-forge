"""Read from an events file what a character holds, and when. The names such files use are in the tables below."""
from typing import Any

# What is in both hands when a clip starts.
START_KEYS = ("initial_gun_both", "initial_prop_both")
# Events after which the named hands hold a thing, or hold nothing.
APPEAR_EVENTS = ("gun_appear", "prop_appear")
VANISH_EVENTS = ("gun_vanish", "prop_vanish")
# On those events: the thing, and the hands or bones.
THING_KEYS = ("gun", "prop")
HOLDER_KEYS = ("hands", "bones")
# The things and where they sit: {thing: {bone: 4x4 matrix}}.
ATTACHMENTS = "attachments"
USUAL_BONES = ("hand.L", "hand.R")


def first_of(entry: dict[str, Any], keys: tuple[str, ...]) -> Any:
    """The value under the first of these keys that an entry has."""
    return next((entry[key] for key in keys if key in entry), None)


def holding_bones(events: dict[str, Any]) -> list[str]:
    """The bones that hold things, from the attachments, or the usual hands."""
    bones = {bone for places in events.get(ATTACHMENTS, {}).values() for bone in places}
    return sorted(bones) or list(USUAL_BONES)


def bones_named(names: list[str] | None, bones: list[str]) -> list[str]:
    """The holding bones an event means: by their full name, by their side ("L"), or all of them."""
    if names is None:
        return bones
    return [bone for bone in bones if any(bone == name or bone.endswith(f".{name}") for name in names)]


def held_props(clip: dict[str, Any], bones: list[str]) -> dict[str, Any] | None:
    """What a clip holds at its start and every change after it; None when its entry says nothing."""
    changes = []
    for event in sorted(clip.get("events", []), key=lambda event: event["frame"]):
        if event["event"] not in APPEAR_EVENTS + VANISH_EVENTS:
            continue
        thing = first_of(event, THING_KEYS) if event["event"] in APPEAR_EVENTS else None
        for bone in bones_named(first_of(event, HOLDER_KEYS), bones):
            # Of a vanish and an appear on one frame only what is held afterwards counts.
            changes = [change for change in changes if (change["frame"], change["bone"]) != (event["frame"], bone)]
            changes.append({"frame": event["frame"], "bone": bone, "prop": thing})
    known = any(key in clip for key in START_KEYS)
    if not known and not changes:
        return None
    start = {bone: first_of(clip, START_KEYS) for bone in bones}
    if not known:
        start = {bone: vanishing_first(clip, bone, bones) for bone in bones}
    return {"start": start, "changes": changes}


def vanishing_first(clip: dict[str, Any], bone: str, bones: list[str]) -> str | None:
    """What a bone must have held at the start: the thing that vanishes from it before anything appears."""
    for event in sorted(clip.get("events", []), key=lambda event: event["frame"]):
        if event["event"] in APPEAR_EVENTS + VANISH_EVENTS and bone in bones_named(first_of(event, HOLDER_KEYS), bones):
            return first_of(event, THING_KEYS) if event["event"] in VANISH_EVENTS else None
    return None
