"""Compare the animations of two GLB files, clip by clip."""
from pathlib import Path
from typing import Any

import numpy as np

from backend.glb import Animation, Channel, Glb

TOLERANCE = 1e-4


def compare_files(older: Path, newer: Path) -> dict[str, Any]:
    """List the clips that are the same, changed, added and removed between two files."""
    result: dict[str, Any] = {"same": [], "changed": [], "added": [], "removed": []}
    with Glb(older) as old_file, Glb(newer) as new_file:
        old = {animation.name: animation for animation in old_file.animations}
        new = {animation.name: animation for animation in new_file.animations}
        result["added"] = sorted(set(new) - set(old))
        result["removed"] = sorted(set(old) - set(new))
        for name in sorted(set(old) & set(new)):
            change = compare_clip(old_file, old[name], new_file, new[name])
            if change is None:
                result["same"].append(name)
            else:
                result["changed"].append(change)
    return result


def compare_clip(old_file: Glb, old: Animation, new_file: Glb, new: Animation) -> dict[str, Any] | None:
    """Describe how one clip differs, or return None when it does not."""
    before = {(channel.node, channel.path): channel for channel in old.channels}
    after = {(channel.node, channel.path): channel for channel in new.channels}
    one_side = sorted(set(before) ^ set(after))
    moved, recounted, reshaped = 0, [], []
    largest, where = 0.0, None
    for key in sorted(set(before) & set(after)):
        old_keys, new_keys = read_keys(old_file, before[key]), read_keys(new_file, after[key])
        if old_keys[0].shape != new_keys[0].shape:
            recounted.append(key)
        elif old_keys[1].shape != new_keys[1].shape:
            if key[1] == "weights" and same_used_shapes(old_keys, new_keys):
                reshaped.append(key)
            else:
                moved += 1
        else:
            difference = largest_difference(old_keys, new_keys, key[1])
            if difference > TOLERANCE:
                moved += 1
            if difference > max(largest, TOLERANCE):
                largest, where = difference, key
    differing = moved + len(recounted) + len(reshaped) + len(one_side)
    if differing == 0:
        return None
    return {
        "clip": new.name,
        "tracks_differ": differing,
        "tracks": len(set(before) | set(after)),
        "largest": None if where is None else round(largest, 5),
        "where": None if where is None else ".".join(where),
        "length_a": round(old.duration, 3),
        "length_b": round(new.duration, 3),
        "only_shapes": differing == len(reshaped),
        "key_count_differs": [".".join(key) for key in recounted],
        "only_in_one": [".".join(key) for key in one_side],
    }


def read_keys(file: Glb, channel: Channel) -> tuple[np.ndarray, np.ndarray]:
    """Read a channel's key times, and its values with one row per key."""
    times = file.read(channel.times)
    values = file.read(channel.values)
    return times, values.reshape(len(times), -1)


def largest_difference(old: tuple[np.ndarray, np.ndarray], new: tuple[np.ndarray, np.ndarray], path: str) -> float:
    """The largest gap in key time or value; a turn and its negative are the same turn."""
    if old[0].size == 0:
        return 0.0
    time_gap = np.abs(old[0] - new[0]).max()
    value_gap = np.abs(old[1] - new[1]).max(axis=1, initial=0.0)
    if path == "rotation":
        value_gap = np.minimum(value_gap, np.abs(old[1] + new[1]).max(axis=1))
    return float(max(time_gap, value_gap.max()))


def same_used_shapes(old: tuple[np.ndarray, np.ndarray], new: tuple[np.ndarray, np.ndarray]) -> bool:
    """Whether two tracks with different numbers of shape keys move the same ones; keys left at 0 do not count."""
    used_before = old[1][:, np.abs(old[1]).max(axis=0) > TOLERANCE]
    used_after = new[1][:, np.abs(new[1]).max(axis=0) > TOLERANCE]
    if used_before.shape != used_after.shape:
        return False
    return largest_difference((old[0], used_before), (new[0], used_after), "weights") <= TOLERANCE
