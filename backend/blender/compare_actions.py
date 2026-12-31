"""Run inside Blender: compare the open file's actions with another file's. ARGS: other, the other Blender file."""
import bpy
import numpy as np

from engine.actions import action_bags

TOLERANCE = 1e-5


def read_curves(action: bpy.types.Action) -> dict[tuple[str, str, int], tuple[np.ndarray, list[str]]]:
    """Every curve of an action: its keys with their handles, and how it moves between them."""
    curves = {}
    for slot, bag in action_bags(action):
        for curve in bag.fcurves:
            keys = curve.keyframe_points
            columns = []
            for name in ("co", "handle_left", "handle_right"):
                values = np.empty(len(keys) * 2)
                keys.foreach_get(name, values)
                columns.append(values)
            kinds = [key.interpolation for key in keys] + [curve.extrapolation, str(curve.mute), str(len(curve.modifiers))]
            curves[(slot.identifier, curve.data_path, curve.array_index)] = (np.concatenate(columns), kinds)
    return curves


def is_same(first: bpy.types.Action, second: bpy.types.Action) -> bool:
    """Tell whether two actions hold the same curves."""
    mine, theirs = read_curves(first), read_curves(second)
    if mine.keys() != theirs.keys():
        return False
    for key, (values, kinds) in mine.items():
        other_values, other_kinds = theirs[key]
        if values.shape != other_values.shape or kinds != other_kinds:
            return False
        if values.size and np.abs(values - other_values).max() > TOLERANCE:
            return False
    return True


def compare_with(path: str) -> dict[str, list[str]]:
    """List the actions the other file changed, added and removed."""
    own = {action.name: action for action in bpy.data.actions}
    with bpy.data.libraries.load(path, link=False) as (source, wanted):
        names = list(source.actions)
        wanted.actions = list(names)
    loaded = dict(zip(names, wanted.actions))
    changed = [name for name in own if name in loaded and not is_same(own[name], loaded[name])]
    for action in loaded.values():
        bpy.data.actions.remove(action)
    return {
        "changed": sorted(changed),
        "added": sorted(set(loaded) - set(own)),
        "removed": sorted(set(own) - set(loaded)),
    }


RESULT = compare_with(ARGS["other"])  # noqa: F821  ARGS is given by the engine.
