"""Commands that list and edit actions. Every edit is made on a copy that takes the action's place once it is done."""

import re
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import bpy
import numpy as np
from mathutils import Quaternion

from engine.registry import CommandError, command, number, vector
from engine.session import SESSION, existing_file, find_armature, same_file

BONE_PATH = re.compile(r'^pose\.bones\["((?:[^"\\]|\\.)*)"\]')

# How near two frames must be to count as the same key.
SAME_FRAME = 0.001


def find_action(name: str) -> bpy.types.Action:
    """Return the action called `name`."""
    action = bpy.data.actions.get(str(name))
    if action is None:
        raise CommandError(f"There is no action named {name}.")
    return action


def free_name(name: Any) -> str:
    """Return a name for an action, refusing an empty one and one already used."""
    if not isinstance(name, str) or not name.strip():
        raise CommandError("The new name is empty.")
    if len(name.encode()) > 255:
        raise CommandError("The new name is too long.")
    if name in bpy.data.actions:
        raise CommandError(f"There is already an action named {name}.")
    return name


def action_bags(action: bpy.types.Action) -> list[tuple[bpy.types.ActionSlot, bpy.types.ActionChannelbag]]:
    """Return each slot of an action with the curves it owns, over all layers and strips."""
    found = []
    for layer in action.layers:
        for strip in layer.strips:
            for slot in action.slots:
                bag = strip.channelbag(slot)
                if bag is not None:
                    found.append((slot, bag))
    return found


def action_curves(action: bpy.types.Action) -> list[bpy.types.FCurve]:
    """Return every curve of an action."""
    return [curve for _slot, bag in action_bags(action) for curve in bag.fcurves]


def curve_bone(curve: bpy.types.FCurve) -> str | None:
    """Return the name of the bone a curve moves, or None for any other curve."""
    match = BONE_PATH.match(curve.data_path)
    if match is None:
        return None
    return bpy.utils.unescape_identifier(match.group(1))


def bone_slot(action: bpy.types.Action, rig: bpy.types.Object) -> bpy.types.ActionSlot:
    """Return the slot of an action that belongs to an armature: the one named after it, else the first with bones."""
    slots = [slot for slot in action.slots if slot.target_id_type in ("OBJECT", "UNSPECIFIED")]
    for slot in slots:
        if slot.identifier == "OB" + rig.name:
            return slot
    for slot, bag in action_bags(action):
        if slot in slots and any(curve_bone(curve) for curve in bag.fcurves):
            return slot
    raise CommandError(f"The action {action.name} has nothing for the armature {rig.name}.")


def frame_range(action: bpy.types.Action) -> list[float]:
    """Return the first and last keyed frame."""
    return [round(float(frame), 4) for frame in action.curve_frame_range]


def describe(action: bpy.types.Action) -> dict[str, Any]:
    """Return one row of the action list."""
    bones: set[str] = set()
    has_shape_keys = False
    has_object_curves = False
    for slot, bag in action_bags(action):
        for curve in bag.fcurves:
            bone = curve_bone(curve)
            if bone is not None:
                bones.add(bone)
            elif slot.target_id_type == "KEY":
                has_shape_keys = True
            else:
                has_object_curves = True
    render = bpy.context.scene.render
    first, last = frame_range(action)
    return {
        "name": action.name,
        "first": first,
        "last": last,
        "fps": round(render.fps / render.fps_base, 4),
        "curves": len(action_curves(action)),
        "bones": sorted(bones),
        "has_shape_keys": has_shape_keys,
        "has_object_curves": has_object_curves,
    }


@contextmanager
def edited_copy(action: bpy.types.Action) -> Iterator[bpy.types.Action]:
    """Give the body a copy of an action to edit. It replaces the action when the body completes, else it is removed."""
    changed = action.copy()
    try:
        yield changed
    except BaseException:
        bpy.data.actions.remove(changed)
        raise
    take_place(action, changed)
    bpy.context.view_layer.update()
    SESSION.unsaved = True


def action_users(action: bpy.types.Action) -> list[tuple[Any, str]]:
    """Return everything that plays an action, an animated thing or an NLA strip, with the slot it uses."""
    found = []
    for user in bpy.data.user_map(subset=[action])[action]:
        data = getattr(user, "animation_data", None)
        if data is None:
            continue
        players = [data, *(strip for track in data.nla_tracks for strip in track.strips)]
        for player in players:
            if player.action == action and player.action_slot is not None:
                found.append((player, player.action_slot.identifier))
    return found


def take_place(old: bpy.types.Action, new: bpy.types.Action) -> None:
    """Put `new` everywhere `old` was, under its name and on the slots of the same names, and remove `old`."""
    name = old.name
    users = action_users(old)
    new.use_fake_user = old.use_fake_user
    old.user_remap(new)
    bpy.data.actions.remove(old)
    new.name = name
    for player, identifier in users:
        slot = next((slot for slot in new.slots if slot.identifier == identifier), None)
        if slot is None and len(player.action_suitable_slots) > 0:
            slot = player.action_suitable_slots[0]
        player.action_slot = slot


def read_anchors(anchors: Any) -> tuple[np.ndarray, np.ndarray]:
    """Return the old and new frames of the anchors, which must both go forward."""
    if not isinstance(anchors, list) or not anchors:
        raise CommandError("anchors must be a list of [old_frame, new_frame] pairs.")
    pairs = np.array([vector(pair, 2, "An anchor") for pair in anchors])
    if len(pairs) > 1 and np.diff(pairs, axis=0).min() < SAME_FRAME:
        raise CommandError("The anchors must go forward in both the old and the new frames.")
    return pairs[:, 0], pairs[:, 1]


def map_frames(frames: np.ndarray, old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Move frames by the piecewise linear map. Outside the anchors they keep their distance to the nearest one."""
    inside = np.interp(frames, old, new)
    return inside + np.minimum(frames - old[0], 0) + np.maximum(frames - old[-1], 0)


def map_slopes(frames: np.ndarray, old: np.ndarray, new: np.ndarray) -> np.ndarray:
    """Return how much the map stretches time at each frame."""
    slopes = np.concatenate(([1.0], np.diff(new) / np.diff(old), [1.0]))
    return slopes[np.searchsorted(old, frames)]


def retime_curve(curve: bpy.types.FCurve, old: np.ndarray, new: np.ndarray) -> None:
    """Move the keys of one curve. Each handle is stretched by the time on its own side of the key."""
    keys = curve.keyframe_points
    points = {name: np.empty(len(keys) * 2) for name in ("co", "handle_left", "handle_right")}
    for name, values in points.items():
        keys.foreach_get(name, values)
    frames = points["co"][::2].copy()
    moved = map_frames(frames, old, new)
    left = (points["handle_left"][::2] - frames) * map_slopes(frames - SAME_FRAME, old, new)
    right = (points["handle_right"][::2] - frames) * map_slopes(frames + SAME_FRAME, old, new)
    points["co"][::2] = moved
    points["handle_left"][::2] = moved + left
    points["handle_right"][::2] = moved + right
    for name, values in points.items():
        keys.foreach_set(name, values)
    curve.update()


def retime_action(action: bpy.types.Action, anchors: Any) -> dict[str, Any]:
    """Move every key and marker of an action through the anchors and return its frames before and after."""
    old, new = read_anchors(anchors)
    if any(len(curve.sampled_points) for curve in action_curves(action)):
        raise CommandError(f"The action {action.name} has baked curves without keys, which cannot be retimed.")
    name = action.name
    before = frame_range(action)
    with edited_copy(action) as changed:
        for curve in action_curves(changed):
            retime_curve(curve, old, new)
        for marker in changed.pose_markers:
            marker.frame = round(float(map_frames(np.array([marker.frame]), old, new)[0]))
        if changed.use_frame_range:
            limits = map_frames(np.array([changed.frame_start, changed.frame_end]), old, new)
            changed.frame_start, changed.frame_end = (float(limit) for limit in limits)
    return {"action": name, "before": before, "after": frame_range(find_action(name))}


def last_key_before(action: bpy.types.Action, frame: float) -> float | None:
    """Return the last keyed frame before `frame`, or None when nothing comes before it."""
    earlier = [
        key.co.x for curve in action_curves(action) for key in curve.keyframe_points if key.co.x < frame - SAME_FRAME
    ]
    return max(earlier, default=None)


@command("actions")
def list_actions() -> list[dict[str, Any]]:
    """Describe every action in the file."""
    return [describe(action) for action in bpy.data.actions]


@command("retime")
def retime(action: str, anchors: list[list[float]]) -> dict[str, Any]:
    """Move the keys of an action so that each old frame lands on its new frame, evenly in between."""
    return retime_action(find_action(action), anchors)


@command("shift")
def shift(action: str, frames: float, from_frame: float | None = None) -> dict[str, Any]:
    """Move all keys by a number of frames, or only those from `from_frame` on."""
    target = find_action(action)
    distance = number(frames, "frames")
    if from_frame is None:
        return retime_action(target, [[0, distance]])
    start = number(from_frame, "from_frame")
    kept = last_key_before(target, start)
    if kept is None:
        return retime_action(target, [[start, start + distance]])
    if start + distance < kept + SAME_FRAME:
        raise CommandError(f"The keys from frame {start:g} would land on or before the key at {kept:g}, which stays.")
    return retime_action(target, [[kept, kept], [start, start + distance]])


@command("scale_range")
def scale_range(action: str, start: float, end: float, factor: float) -> dict[str, Any]:
    """Stretch or squeeze the keys between two frames. The keys after them follow along."""
    first = number(start, "start")
    last = number(end, "end")
    scale = number(factor, "factor")
    if last <= first or scale <= 0:
        raise CommandError("end must be after start, and factor must be above zero.")
    return retime_action(find_action(action), [[first, first], [last, first + (last - first) * scale]])


@command("copy_action")
def copy_action(source: str, name: str) -> dict[str, Any]:
    """Make a copy of an action under a new name."""
    original = find_action(source)
    new_name = free_name(name)
    copy = original.copy()
    copy.name = new_name
    copy.use_fake_user = True
    SESSION.unsaved = True
    return describe(copy)


@command("delete_action")
def delete_action(name: str) -> dict[str, Any]:
    """Remove an action. An armature that was showing it shows none."""
    action = find_action(name)
    bpy.data.actions.remove(action)
    SESSION.unsaved = True
    return {"deleted": name, "actions": len(bpy.data.actions)}


@command("rename_action")
def rename_action(name: str, new_name: str) -> dict[str, Any]:
    """Give an action another name."""
    action = find_action(name)
    action.name = free_name(new_name)
    SESSION.unsaved = True
    return {"name": action.name, "was": name}


def load_actions(path: Path, names: list[str]) -> list[bpy.types.Action]:
    """Copy actions out of a Blender file, in the order of `names`. Nothing is loaded when one is missing."""
    if bpy.data.filepath and same_file(path, Path(bpy.data.filepath)):
        # Blender refuses to load from the file it has open, so its saved state is read through a copy.
        with tempfile.TemporaryDirectory(prefix="model_forge_") as folder:
            return load_actions(Path(shutil.copy(path, Path(folder) / "source.blend")), names)
    known = set(bpy.data.libraries)
    with bpy.data.libraries.load(str(path), link=False) as (source, wanted):
        missing = [name for name in names if name not in source.actions]
        if not missing:
            wanted.actions = list(names)
    # The loaded actions belong to this file now, so the entry Blender leaves for the other one is not needed.
    for library in set(bpy.data.libraries) - known:
        if not library.users_id:
            bpy.data.libraries.remove(library)
    if missing:
        raise CommandError(f"The other file has no action named: {', '.join(missing)}. Nothing was changed.")
    return list(wanted.actions)


@command("replace_actions_from")
def replace_actions_from(blend: str, actions: list[str]) -> dict[str, Any]:
    """Bring actions in from another Blender file in place of the ones of the same names.

    One that the open file no longer has is added. Every other action stays as it is.
    """
    path = existing_file(blend, "Blender file")
    if not isinstance(actions, list) or not actions or not all(isinstance(name, str) for name in actions):
        raise CommandError("actions must be a list of names.")
    names = list(dict.fromkeys(actions))
    # Looked up first, because the loaded ones share these names until they take their place.
    present = {name: bpy.data.actions.get(name) for name in names}
    replaced = []
    added = []
    for name, loaded in zip(names, load_actions(path, names)):
        if present[name] is None:
            loaded.use_fake_user = True
            loaded.name = name
            added.append(name)
        else:
            take_place(present[name], loaded)
            replaced.append(name)
    bpy.context.view_layer.update()
    SESSION.unsaved = True
    return {"from": str(path), "replaced": replaced, "added": added}


def rotation_channel(bone: bpy.types.PoseBone, rotation: list[float]) -> tuple[str, list[float], list[float]]:
    """Return the rotation channel the bone really uses, with a w, x, y, z quaternion and the rest value in it."""
    quaternion = Quaternion(rotation)
    if quaternion.magnitude < 0.0001:
        raise CommandError("rotation_quaternion has no length.")
    quaternion.normalize()
    if bone.rotation_mode == "QUATERNION":
        return "rotation_quaternion", list(quaternion), [1.0, 0.0, 0.0, 0.0]
    if bone.rotation_mode == "AXIS_ANGLE":
        axis, angle = quaternion.to_axis_angle()
        return "rotation_axis_angle", [angle, *axis], [0.0, 0.0, 1.0, 0.0]
    return "rotation_euler", list(quaternion.to_euler(bone.rotation_mode)), [0.0, 0.0, 0.0]


def near_turn(channel: str, values: list[float], now: list[float]) -> list[float]:
    """Return the same rotation written the way nearest the curves' present value, so nothing spins between keys."""
    if channel == "rotation_quaternion" and sum(a * b for a, b in zip(values, now)) < 0:
        return [-value for value in values]
    if channel == "rotation_euler":
        turn = 2 * np.pi
        return [value + turn * round((old - value) / turn) for value, old in zip(values, now)]
    return values


def new_curve(bag: bpy.types.ActionChannelbag, path: str, index: int, bone: str, around: list[float], rest: float):
    """Make a curve for a channel that had none, holding the rest value on the frames in `around`."""
    curve = bag.fcurves.new(path, index=index, group_name=bone)
    for frame in around:
        curve.keyframe_points.insert(frame, rest).interpolation = "LINEAR"
    return curve


def write_key(curve: bpy.types.FCurve, frame: float, value: float) -> None:
    """Put a value on one frame. An existing key keeps its kind, a new one takes that of the key before it."""
    keys = curve.keyframe_points
    for key in keys:
        if abs(key.co.x - frame) < SAME_FRAME:
            change = value - key.co.y
            key.co.y = value
            key.handle_left.y += change
            key.handle_right.y += change
            curve.update()
            return
    model = None
    for key in keys:
        if model is None or key.co.x < frame:
            model = (key.interpolation, key.handle_left_type, key.handle_right_type)
    key = keys.insert(frame, value)
    if model is not None:
        key.interpolation, key.handle_left_type, key.handle_right_type = model
    curve.update()


def key_channel(
    bag: bpy.types.ActionChannelbag,
    bone: bpy.types.PoseBone,
    channel: str,
    values: list[float],
    rest: list[float],
    frame: float,
    limits: list[float],
) -> list[float]:
    """Key every axis of one channel of a bone and return the values written.

    A channel without curves gets rest keys on the frames either side, so the other frames stay as they were.
    """
    path = bone.path_from_id(channel)
    first, last = limits
    around = []
    if frame > first:
        around.append(max(first, min(frame - 1, last)))
    if frame < last:
        around.append(min(last, max(frame + 1, first)))
    curves = []
    for index in range(len(values)):
        curve = bag.fcurves.find(path, index=index)
        if curve is None:
            curve = new_curve(bag, path, index, bone.name, around, rest[index])
        curves.append(curve)
    now = [curve.evaluate(frame) for curve in curves]
    written = near_turn(channel, values, now)
    for curve, value in zip(curves, written):
        write_key(curve, frame, value)
    return written


@command("set_key")
def set_key(
    action: str,
    bone: str,
    frame: float,
    rotation_quaternion: list[float] | None = None,
    location: list[float] | None = None,
    armature: str | None = None,
) -> dict[str, Any]:
    """Write a bone's rotation, location or both on one frame, in the space of the bone's own channels."""
    target = find_action(action)
    rig = find_armature(armature)
    pose_bone = rig.pose.bones.get(str(bone))
    if pose_bone is None:
        raise CommandError(f"The armature {rig.name} has no bone named {bone}.")
    if rotation_quaternion is None and location is None:
        raise CommandError("Give rotation_quaternion, location or both.")
    at = number(frame, "frame")
    channels = []
    if rotation_quaternion is not None:
        channels.append(rotation_channel(pose_bone, vector(rotation_quaternion, 4, "rotation_quaternion")))
    if location is not None:
        channels.append(("location", vector(location, 3, "location"), [0.0, 0.0, 0.0]))
    identifier = bone_slot(target, rig).identifier
    written = {}
    with edited_copy(target) as changed:
        limits = frame_range(changed)
        bag = next(bag for slot, bag in action_bags(changed) if slot.identifier == identifier)
        for channel, values, rest in channels:
            values = key_channel(bag, pose_bone, channel, values, rest, at, limits)
            written[channel] = [round(value, 6) for value in values]
    return {"action": action, "bone": bone, "frame": at, "written": written, "range": frame_range(find_action(action))}
