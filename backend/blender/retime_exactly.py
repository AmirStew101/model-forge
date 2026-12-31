"""Run inside Blender: make an action ready to be retimed so that its motion follows the anchors exactly.

A retime moves keys. This puts a key on every anchor, where the speed changes, without changing the motion, and fixes
every handle where it is. ARGS: action, its name; frames, the anchors' old frames.
"""
import bpy
from exact_keys import add_key, fix_handles

from engine.actions import action_curves


def make_ready(name: str, frames: list[float]) -> int:
    """Fix the handles and add the keys; return how many were added."""
    added = 0
    for curve in action_curves(bpy.data.actions[name]):
        fix_handles(curve)
        for frame in frames:
            added += add_key(curve, frame)
        curve.update()
    return added


RESULT = {"keys_added": make_ready(ARGS["action"], ARGS["frames"])}  # noqa: F821  ARGS is given by the engine.
