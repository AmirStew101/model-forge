"""Run inside Blender: put every curve of an action back as a copy of it has them, but for some bones.

ARGS: action, its name; before, the name of the copy made before it changed; bones, the bones that may differ.
"""
import bpy

from engine.actions import action_bags, curve_bone


def put_back(name: str, before: str, bones: list[str]) -> int:
    """Copy the curves of every other bone from the copy and return how many there were."""
    bags = {slot.identifier: bag for slot, bag in action_bags(bpy.data.actions[name])}
    for bag in bags.values():
        for curve in [curve for curve in bag.fcurves if curve_bone(curve) not in bones]:
            bag.fcurves.remove(curve)
    copied = 0
    for slot, bag in action_bags(bpy.data.actions[before]):
        if slot.identifier not in bags:
            raise ValueError(f"the action no longer moves {slot.identifier[2:]}")
        for curve in bag.fcurves:
            if curve_bone(curve) not in bones:
                bags[slot.identifier].fcurves.new_from_fcurve(curve)
                copied += 1
    return copied


RESULT = {"put_back": put_back(ARGS["action"], ARGS["before"], ARGS["bones"])}  # noqa: F821  ARGS is given by the engine.
