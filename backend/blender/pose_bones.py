"""Run inside Blender: change the pose of some bones in one action by the rule in backend/pose_change.py.

ARGS: action, its name; changes and span, as the page sent them; last, the clip's last frame; step, how many frames
apart the new keys may be. A bone's own frame is the same in Blender and in the GLB, so a turn is used as it is. A move
is given in the parent's frame of the GLB and is brought into the bone's own, which is what Blender keys.
"""
import bpy
import numpy as np
from exact_keys import add_key, fix_handles
from mathutils import Matrix, Quaternion, Vector

from backend.pose_change import SAME_FRAME, BoneChange, Span, read_changes
from engine.actions import action_bags, bone_slot, near_turn
from engine.session import find_armature

GLB_AXES = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0)))
CHANNELS = {"QUATERNION": ("rotation_quaternion", 4), "AXIS_ANGLE": ("rotation_axis_angle", 4)}


def region(span: Span) -> tuple[float, float]:
    """The first and last frame the change reaches."""
    frames = span.key_frames()
    return float(frames[0]), float(frames[-1])


def rest_values(channel: str) -> list[float]:
    """What a channel holds when nothing keys it."""
    return {"rotation_quaternion": [1.0, 0.0, 0.0, 0.0], "rotation_axis_angle": [0.0, 0.0, 1.0, 0.0]}.get(channel, [0.0] * 3)


def curves_of(bag: bpy.types.ActionChannelbag, bone: bpy.types.PoseBone, channel: str, first: float, last: float) -> list:
    """The curves of a channel, one for each axis; a missing one is made and holds the rest value."""
    path = bone.path_from_id(channel)
    curves = []
    for index, rest in enumerate(rest_values(channel)):
        curve = bag.fcurves.find(path, index=index)
        if curve is None:
            curve = bag.fcurves.new(path, index=index, group_name=bone.name)
            for frame in (first, last):
                curve.keyframe_points.insert(frame, rest).interpolation = "LINEAR"
        curves.append(curve)
    return curves


def frames_to_key(curves: list[bpy.types.FCurve], span: Span, step: float) -> np.ndarray:
    """The frames of the changed stretch: its own keys, close steps through the blends and wherever the motion curves."""
    low, high = region(span)
    keys = [key for curve in curves for key in curve.keyframe_points if low <= key.co.x <= high]
    bends = any(key.interpolation == "BEZIER" for curve in curves for key in curve.keyframe_points)
    steps = np.arange(np.ceil(low / step) * step, high + 1e-6, step)
    if not bends:
        steps = steps[(steps <= span.start) | (steps >= span.end)]
    frames = np.unique(np.concatenate([[key.co.x for key in keys], steps, span.key_frames()]))
    return frames[np.concatenate([[True], np.diff(frames) > SAME_FRAME])]


def write_stretch(curve: bpy.types.FCurve, frames: np.ndarray, values: np.ndarray) -> None:
    """Replace the keys of one stretch of a curve, leaving the motion before and after it as it was."""
    keys = curve.keyframe_points
    fix_handles(curve)
    for edge in (frames[0], frames[-1]):
        if not add_key(curve, float(edge)) and not any(abs(key.co.x - edge) < SAME_FRAME for key in keys):
            keys.insert(float(edge), curve.evaluate(float(edge)), options={"FAST"})
    inner = [key for key in keys if frames[0] + SAME_FRAME < key.co.x < frames[-1] - SAME_FRAME]
    for place in sorted((i for i, key in enumerate(keys) if any(key == other for other in inner)), reverse=True):
        keys.remove(keys[place], fast=True)
    for frame, value in zip(frames[1:-1], values[1:-1]):
        keys.insert(float(frame), float(value), options={"FAST"})
    for key in keys:
        if frames[0] - SAME_FRAME < key.co.x < frames[-1] + SAME_FRAME:
            place = int(np.abs(frames - key.co.x).argmin())
            key.handle_left.y += values[place] - key.co.y
            key.handle_right.y += values[place] - key.co.y
            key.co.y = values[place]
            if place < len(frames) - 1:
                key.interpolation = "LINEAR"
    curve.update()


def as_quaternions(bone: bpy.types.PoseBone, values: np.ndarray) -> np.ndarray:
    """A rotation channel's values as x, y, z, w quaternions."""
    rows = []
    for row in values:
        if bone.rotation_mode == "QUATERNION":
            turn = Quaternion(row).normalized()
        elif bone.rotation_mode == "AXIS_ANGLE":
            turn = Quaternion(Vector(row[1:]), row[0])
        else:
            turn = bone.rotation_euler.__class__(row, bone.rotation_mode).to_quaternion()
        rows.append((turn.x, turn.y, turn.z, turn.w))
    return np.array(rows)


def as_channel(bone: bpy.types.PoseBone, channel: str, turns: np.ndarray, before: np.ndarray) -> np.ndarray:
    """Quaternions as the bone's own rotation channel holds them, each written the way nearest the one before."""
    rows = []
    near = list(before[0])
    for x, y, z, w in turns:
        turn = Quaternion((w, x, y, z))
        if bone.rotation_mode == "QUATERNION":
            row = list(turn)
        elif bone.rotation_mode == "AXIS_ANGLE":
            axis, angle = turn.to_axis_angle()
            row = [angle, *axis]
        else:
            row = list(turn.to_euler(bone.rotation_mode))
        near = [float(value) for value in near_turn(channel, row, near)]
        rows.append(near)
    return np.array(rows)


def free_to_move(rig: bpy.types.Object, name: str) -> None:
    """Loosen a bone that is joined to its parent's tip, which Blender would otherwise not move."""
    if not rig.data.bones[name].use_connect:
        return
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    rig.data.edit_bones[name].use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")


def move_in_bone(rig: bpy.types.Object, change: BoneChange) -> None:
    """Bring a move from the parent's frame, as the GLB has it, into the bone's own frame."""
    bone = rig.data.bones[change.bone]
    rest = bone.matrix_local.to_3x3()
    into_parent = bone.parent.matrix_local.to_3x3().inverted() @ rest if bone.parent else GLB_AXES @ rest
    change.move = np.array(into_parent.normalized().inverted() @ Vector(change.move))


def change_bone(rig: bpy.types.Object, bag: bpy.types.ActionChannelbag, change: BoneChange, span: Span, step: float) -> int:
    """Change one bone's curves and return how many keys the changed stretch now has."""
    bone = rig.pose.bones[change.bone]
    count = 0
    for path in change.paths():
        if path == "translation":
            channel = "location"
            free_to_move(rig, change.bone)
            move_in_bone(rig, change)
        else:
            channel = CHANNELS.get(bone.rotation_mode, ("rotation_euler", 3))[0]
        curves = curves_of(bag, bone, channel, 0.0, span.last)
        frames = frames_to_key(curves, span, step)
        before = np.array([[curve.evaluate(float(frame)) for curve in curves] for frame in frames])
        weights = span.weights(frames)
        if path == "translation":
            after = change.apply(path, before, weights)
        else:
            after = as_channel(bone, channel, change.apply(path, as_quaternions(bone, before), weights), before)
            after[weights == 0] = before[weights == 0]
        for index, curve in enumerate(curves):
            write_stretch(curve, frames, after[:, index])
        count += len(frames)
    return count


def change_pose(name: str) -> int:
    """Make every change in the action."""
    rig = find_armature(ARGS.get("armature"))  # noqa: F821  ARGS is given by the engine.
    action = bpy.data.actions[name]
    slot = bone_slot(action, rig)
    bag = next(bag for owner, bag in action_bags(action) if owner.identifier == slot.identifier)
    span = Span(ARGS["span"], ARGS["last"])  # noqa: F821
    changes = read_changes(ARGS["changes"])  # noqa: F821
    lacking = [change.bone for change in changes if change.bone not in rig.pose.bones]
    if lacking:
        raise ValueError(f"the Blender file has no bone called {', '.join(lacking)}")
    return sum(change_bone(rig, bag, change, span, ARGS["step"]) for change in changes)  # noqa: F821


RESULT = {"keys": change_pose(ARGS["action"])}  # noqa: F821
