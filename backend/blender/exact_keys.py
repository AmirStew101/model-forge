"""Helpers for scripts that run inside Blender: put keys on a curve without changing how it moves."""
import bpy

from engine.actions import SAME_FRAME

STEPS = 60

Point = tuple[float, float]


def between(first: Point, second: Point, share: float) -> Point:
    """The point at a share of the way from one to another."""
    return first[0] + (second[0] - first[0]) * share, first[1] + (second[1] - first[1]) * share


def handles_as_played(left: bpy.types.Keyframe, right: bpy.types.Keyframe) -> list[Point]:
    """The four points of a curve between two keys, with overlong handles shortened as Blender does when it plays."""
    start, end = tuple(left.co), tuple(right.co)
    out, back = tuple(left.handle_right), tuple(right.handle_left)
    length = abs(out[0] - start[0]) + abs(end[0] - back[0])
    if length > end[0] - start[0]:
        share = (end[0] - start[0]) / length
        out, back = between(start, out, share), between(end, back, share)
    return [start, out, back, end]


def split(points: list[Point], frame: float) -> tuple[list[Point], list[Point]]:
    """Cut a curve in two at a frame without changing its shape."""
    low, high = 0.0, 1.0
    for _step in range(STEPS):
        share = (low + high) / 2
        first = [between(points[i], points[i + 1], share) for i in range(3)]
        second = [between(first[i], first[i + 1], share) for i in range(2)]
        middle = between(second[0], second[1], share)
        if middle[0] < frame:
            low = share
        else:
            high = share
    return [points[0], first[0], second[0], middle], [middle, second[1], first[2], points[3]]


def fix_handles(curve: bpy.types.FCurve) -> None:
    """Keep every handle where it is, because Blender would otherwise work the automatic ones out again."""
    for key in curve.keyframe_points:
        key.handle_left_type = key.handle_right_type = "FREE"


def add_key(curve: bpy.types.FCurve, frame: float) -> bool:
    """Put a key on a frame between two others, leaving the motion as it was. Returns whether one was needed.

    The curve's handles must have been fixed.
    """
    keys = curve.keyframe_points
    if any(abs(key.co.x - frame) < SAME_FRAME for key in keys):
        return False
    place = next((i for i in range(len(keys) - 1) if keys[i].co.x < frame < keys[i + 1].co.x), None)
    if place is None:
        return False
    kind = keys[place].interpolation
    if kind != "BEZIER":
        key = keys.insert(frame, curve.evaluate(frame), options={"FAST"})
        key.interpolation = kind
        return True
    before, after = split(handles_as_played(keys[place], keys[place + 1]), frame)
    keys.insert(frame, before[3][1], options={"FAST"}).interpolation = kind
    left, key, right = keys[place], keys[place + 1], keys[place + 2]
    key.handle_left_type = key.handle_right_type = "FREE"
    left.handle_right, key.handle_left = before[1], before[2]
    key.handle_right, right.handle_left = after[1], after[2]
    return True
