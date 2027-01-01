"""The command that writes a character and its actions as one GLB."""

import json
import os
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import bpy

from engine.actions import action_curves, curve_bone, find_action
from engine.registry import CommandError, command
from engine.session import find_armature, output_file
from engine.view import showing

# How a character is exported for a game: every action by itself, one key on every frame, textures as they are.
PIPELINE_SETTINGS: dict[str, Any] = {
    "export_format": "GLB",
    "export_animations": True,
    "export_animation_mode": "ACTIONS",
    "export_frame_range": False,
    "export_force_sampling": True,
    "export_skins": True,
    "export_yup": True,
    "export_image_format": "AUTO",
    "export_optimize_animation_size": False,
    "export_bake_animation": False,
    "export_morph_animation": False,
}


def is_skinned_to(item: bpy.types.Object, rig: bpy.types.Object) -> bool:
    """Tell whether an object is a mesh the armature deforms."""
    if item.type != "MESH":
        return False
    return any(modifier.type == "ARMATURE" and modifier.object == rig for modifier in item.modifiers)


def model_meshes(rig: bpy.types.Object) -> list[bpy.types.Object]:
    """Return the meshes an armature deforms that belong to the model: the ones that are shown.

    A hidden mesh on the same armature, such as an older copy of the body, is not part of the model. When every
    mesh the armature deforms is hidden, all of them are the model.
    """
    deformed = [item for item in bpy.context.view_layer.objects if is_skinned_to(item, rig)]
    return [item for item in deformed if item.visible_get()] or deformed


@contextmanager
def only_selected(items: list[bpy.types.Object]) -> Iterator[None]:
    """Select just these objects for the length of the body. Hidden ones are shown meanwhile."""
    layer = bpy.context.view_layer
    chosen = [item for item in layer.objects if item.select_get()]
    active = layer.objects.active
    hidden = [(item, item.hide_get(), item.hide_viewport, item.hide_select) for item in items]
    try:
        for item in items:
            item.hide_viewport = item.hide_select = False
            item.hide_set(False)
        for item in layer.objects:
            item.select_set(item in items)
        missing = [item.name for item in items if not item.select_get()]
        if missing:
            raise CommandError(f"These objects are in a hidden collection and cannot be exported: {', '.join(missing)}.")
        layer.objects.active = items[0]
        yield
    finally:
        for item in layer.objects:
            item.select_set(item in chosen)
        layer.objects.active = active
        for item, hide, hide_viewport, hide_select in hidden:
            item.hide_set(hide)
            item.hide_viewport = hide_viewport
            item.hide_select = hide_select


@contextmanager
def undeformed_meshes() -> Iterator[None]:
    """Stop every mesh from being deformed for the length of the body.

    The exporter steps through every frame of every action and reads only bones and shape key values, so posing the
    surfaces on each of them is wasted time. The meshes themselves are always written without their modifiers.
    """
    modifiers = [modifier for item in bpy.data.objects for modifier in item.modifiers if modifier.show_viewport]
    for modifier in modifiers:
        modifier.show_viewport = False
    try:
        yield
    finally:
        for modifier in modifiers:
            modifier.show_viewport = True


@contextmanager
def only_actions(names: list[str]) -> Iterator[None]:
    """Have the exporter leave out every other action, through the list its own Filter Actions panel fills."""
    from io_scene_gltf2 import GLTF2_filter_action

    every_action = list(bpy.data.actions)
    bpy.types.Scene.gltf_action_filter = bpy.props.CollectionProperty(type=GLTF2_filter_action)
    rows = bpy.data.scenes[0].gltf_action_filter
    try:
        rows.clear()
        for action in every_action:
            row = rows.add()
            row.action = action
            row.keep = action.name in names
        yield
    finally:
        bpy.data.scenes[0].gltf_action_filter.clear()
        del bpy.types.Scene.gltf_action_filter


@contextmanager
def finer_frames(names: list[str], samples: int) -> Iterator[None]:
    """Give every frame of the actions `samples` frames of the scene, so the exporter's whole frames fall between keys.

    The keys are not touched. The scene's time stretching plays them slower, its frame rate rises by as much, and
    each action's range is set to match, so the times written are still the seconds of the original clip.
    """
    render = bpy.context.scene.render
    actions = [bpy.data.actions[name] for name in names]
    clock = (render.fps, render.frame_map_old, render.frame_map_new)
    ranges = [(action.use_frame_range, action.frame_start, action.frame_end) for action in actions]
    try:
        if samples > 1:
            render.fps = clock[0] * samples
            render.frame_map_old, render.frame_map_new = 1, samples
            for action in actions:
                start, end = action.frame_range
                action.use_frame_range = True
                action.frame_start, action.frame_end = start * samples, end * samples
        yield
    finally:
        render.fps, render.frame_map_old, render.frame_map_new = clock
        for action, (use_range, start, end) in zip(actions, ranges):
            action.frame_start, action.frame_end = start, end
            action.use_frame_range = use_range


def read_glb(path: Path) -> dict[str, Any]:
    """Return the JSON part of a GLB."""
    with path.open("rb") as stream:
        stream.seek(12)
        length, _kind = struct.unpack("<II", stream.read(8))
        return json.loads(stream.read(length))


def animation_lengths(document: dict[str, Any]) -> dict[str, float]:
    """Return the length in seconds of every animation in a GLB, by name."""
    lengths = {}
    for animation in document.get("animations", []):
        ends = [document["accessors"][sampler["input"]]["max"][0] for sampler in animation["samplers"]]
        lengths[animation["name"]] = round(max(ends), 5)
    return lengths


def moves_bones(action: bpy.types.Action) -> bool:
    """Tell whether an action keys any bone, which is what the exporter needs to write it for an armature."""
    return any(curve_bone(curve) for curve in action_curves(action))


def wanted_actions(actions: list[str] | None) -> list[str]:
    """Return the names of the actions to export: the ones asked for, or every one that moves bones."""
    if actions is None:
        names = [action.name for action in bpy.data.actions if moves_bones(action)]
    elif not isinstance(actions, list):
        raise CommandError("actions must be a list of names.")
    else:
        names = list(dict.fromkeys(actions))
        still = [name for name in names if not moves_bones(find_action(name))]
        if still:
            raise CommandError(f"These actions move no bones: {', '.join(still)}.")
    if not names:
        raise CommandError("There is no action to export.")
    return names


@command("export_glb")
def export_glb(
    path: str,
    actions: list[str] | None = None,
    armature: str | None = None,
    shape_keys: bool = False,
    trim_to_keyed: bool = True,
    samples_per_frame: int = 1,
) -> dict[str, Any]:
    """Write the armature, the model's meshes on it and its actions as one GLB, with the pipeline's settings.

    `shape_keys` true also writes the movement of shape keys, which the pipeline's settings leave out.
    `trim_to_keyed` leaves out the bone channels an action does not key, so that clips can be layered. One that a
    constraint or driver moves is still written. `samples_per_frame` 2 or 4 also writes halves or quarters of a frame.
    The file only appears once it is complete and holds the actions that were wanted.
    """
    target = output_file(path, ".glb")
    rig = find_armature(armature)
    names = wanted_actions(actions)
    meshes = model_meshes(rig)
    left_out = [item.name for item in bpy.context.view_layer.objects if item.type == "MESH" and item not in meshes]
    if samples_per_frame not in (1, 2, 4):
        raise CommandError("samples_per_frame must be 1, 2 or 4.")
    settings = {
        **PIPELINE_SETTINGS,
        "use_selection": True,
        "export_morph_animation": shape_keys is True,
        # Off, the exporter drops the channels that no curve moves and that stay still.
        "export_optimize_animation_keep_anim_armature": trim_to_keyed is not True,
    }
    partial = target.with_name(target.stem + ".partial.glb")
    try:
        first = find_action(names[0])
        with showing(first, rig), only_selected([rig, *meshes]), only_actions(names), undeformed_meshes():
            with finer_frames(names, samples_per_frame):
                bpy.ops.export_scene.gltf(filepath=str(partial), **settings)
        document = read_glb(partial)
        lengths = animation_lengths(document)
        if sorted(lengths) != sorted(names):
            missing = sorted(set(names) ^ set(lengths))
            raise CommandError(f"The exporter wrote other actions than asked. They differ in: {', '.join(missing)}.")
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return {
        "path": str(target),
        "bytes": target.stat().st_size,
        "animations": lengths,
        "meshes": [item.name for item in meshes],
        "left_out": left_out,
    }
