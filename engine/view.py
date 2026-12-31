"""Commands that look at an action without changing the file: sampled transforms and still pictures."""

import math
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import bpy
from mathutils import Matrix, Vector

from engine.actions import bone_slot, find_action
from engine.registry import CommandError, command, number
from engine.session import find_armature, output_file

# The player's eye, in meters, and the vertical opening of its camera, in degrees.
EYE_HEIGHT = 1.6
EYE_DISTANCE = 3.0
EYE_ANGLE = 60.0

# Color behind the character in a still, dark enough for pale and light models.
BACKDROP = (0.05, 0.05, 0.06)

# Which way the character looks, as a direction on the ground. A character imported from a GLB looks along -Y.
FACINGS: dict[str, tuple[float, float]] = {"-Y": (0, -1), "+Y": (0, 1), "+X": (1, 0), "-X": (-1, 0)}


def animated_owners(action: bpy.types.Action, rig: bpy.types.Object) -> list[tuple[Any, bpy.types.ActionSlot]]:
    """Return what an action moves, each with its slot: the armature, and objects and shape keys it has slots for."""
    owners: list[tuple[Any, bpy.types.ActionSlot]] = [(rig, bone_slot(action, rig))]
    slots = {slot.identifier: slot for slot in action.slots}
    for item in bpy.data.objects:
        if item != rig and "OB" + item.name in slots:
            owners.append((item, slots["OB" + item.name]))
    for item in bpy.data.shape_keys:
        if "KE" + item.name in slots:
            owners.append((item, slots["KE" + item.name]))
    return owners


def number_properties(rig: bpy.types.Object) -> dict[str, float]:
    """Return the armature's own number properties, which an action can also move."""
    return {key: value for key, value in rig.items() if isinstance(value, (int, float))}


@contextmanager
def showing(action: bpy.types.Action, rig: bpy.types.Object) -> Iterator[None]:
    """Show an action on the armature for the length of the body, then put everything back.

    Bones the action does not key stand at rest, as they do in the export.
    """
    scene = bpy.context.scene
    frame = (scene.frame_current, scene.frame_subframe)
    pose = [bone.matrix_basis.copy() for bone in rig.pose.bones]
    properties = number_properties(rig)
    kept = []
    try:
        for owner, slot in animated_owners(action, rig):
            had_data = owner.animation_data is not None
            data = owner.animation_data_create()
            kept.append((owner, had_data, data.action, data.action_slot, data.use_nla))
            data.use_nla = False
            data.action = action
            data.action_slot = slot
        for bone in rig.pose.bones:
            bone.matrix_basis = Matrix.Identity(4)
        yield
    finally:
        for owner, had_data, old_action, old_slot, use_nla in kept:
            data = owner.animation_data
            data.action = old_action
            if old_action is not None:
                data.action_slot = old_slot
            data.use_nla = use_nla
            if not had_data:
                owner.animation_data_clear()
        # Showing the frame poses the keyed bones, so the pose itself comes after: it may have been set by hand.
        scene.frame_set(frame[0], subframe=frame[1])
        for bone, matrix in zip(rig.pose.bones, pose):
            bone.matrix_basis = matrix
        for key, value in properties.items():
            rig[key] = value


def go_to(scene: bpy.types.Scene, frame: float) -> None:
    """Show a frame, which may lie between two whole ones."""
    whole = math.floor(frame)
    scene.frame_set(whole, subframe=frame - whole)


def transform(matrix: Matrix) -> dict[str, list[float]]:
    """Return the location and the w, x, y, z quaternion of a matrix."""
    location, rotation, _scale = matrix.decompose()
    return {
        "location": [round(value, 6) for value in location],
        "quaternion": [round(value, 6) for value in rotation],
    }


def sample_bone(rig: bpy.types.Object, name: str) -> dict[str, dict[str, list[float]]]:
    """Return where an evaluated bone is, in its own channel space (pose) and in the armature's (armature)."""
    bone = rig.pose.bones[name]
    local = rig.convert_space(pose_bone=bone, matrix=bone.matrix, from_space="POSE", to_space="LOCAL")
    return {"pose": transform(local), "armature": transform(bone.matrix)}


@command("pose_sample")
def pose_sample(
    action: str,
    frames: list[float],
    bones: list[str],
    armature: str | None = None,
) -> dict[str, Any]:
    """Return the evaluated transforms of some bones on some frames of an action."""
    target = find_action(action)
    rig = find_armature(armature)
    if not isinstance(frames, list) or not isinstance(bones, list) or not frames or not bones:
        raise CommandError("frames and bones must be lists with at least one entry.")
    wanted = [number(frame, "A frame") for frame in frames]
    for name in bones:
        if name not in rig.pose.bones:
            raise CommandError(f"The armature {rig.name} has no bone named {name}.")
    samples = []
    with showing(target, rig):
        for frame in wanted:
            go_to(bpy.context.scene, frame)
            evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
            samples.append({"frame": frame, "bones": {name: sample_bone(evaluated, name) for name in bones}})
    return {"action": action, "armature": rig.name, "samples": samples}


def middle_height(rig: bpy.types.Object, scene: bpy.types.Scene) -> float:
    """Return the height halfway up the posed skeleton, where the camera looks."""
    evaluated = rig.evaluated_get(scene.view_layers[0].depsgraph)
    heights = [(evaluated.matrix_world @ point).z for bone in evaluated.pose.bones for point in (bone.head, bone.tail)]
    return (min(heights) + max(heights)) / 2


def eye_matrix(view: str, facing: str, height: float) -> Matrix:
    """Return the camera's place: the player's eye on one side of the origin, looking at `height` above it."""
    forward = Vector((*FACINGS[facing], 0.0))
    left = Vector((-forward.y, forward.x, 0.0))
    sides = {"front": forward, "behind": -forward, "side": left}
    place = sides[view] * EYE_DISTANCE + Vector((0.0, 0.0, EYE_HEIGHT))
    look = Vector((0.0, 0.0, height)) - place
    return Matrix.Translation(place) @ look.to_track_quat("-Z", "Y").to_matrix().to_4x4()


@contextmanager
def picture_scene(width: int, height: int) -> Iterator[bpy.types.Scene]:
    """Give the body a copy of the scene set up for a workbench still, and remove it and its camera after.

    The copy is the window's scene meanwhile, because a render takes its frame from there.
    """
    window = bpy.context.window
    shown = window.scene
    scene = shown.copy()
    world = bpy.data.worlds.new("engine_backdrop")
    lens = bpy.data.cameras.new("engine_eye")
    camera = bpy.data.objects.new("engine_eye", lens)
    try:
        window.scene = scene
        scene.collection.objects.link(camera)
        scene.camera = camera
        lens.sensor_fit = "VERTICAL"
        lens.angle_y = math.radians(EYE_ANGLE)
        lens.clip_start = 0.01
        render = scene.render
        render.engine = "BLENDER_WORKBENCH"
        render.resolution_x, render.resolution_y, render.resolution_percentage = width, height, 100
        render.use_border = render.use_compositing = render.use_sequencer = False
        render.image_settings.media_type = "IMAGE"
        render.image_settings.file_format = "PNG"
        render.image_settings.color_mode = "RGB"
        render.film_transparent = False
        world.color = BACKDROP
        scene.world = world
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "TEXTURE"
        yield scene
    finally:
        window.scene = shown
        bpy.data.scenes.remove(scene)
        bpy.data.worlds.remove(world)
        bpy.data.objects.remove(camera)
        bpy.data.cameras.remove(lens)


@command("render")
def render_still(
    action: str,
    frame: float,
    view: str,
    path: str,
    width: int = 960,
    height: int = 720,
    facing: str = "-Y",
    armature: str | None = None,
) -> dict[str, Any]:
    """Render one frame of an action to a PNG, seen from the player's eye 3 m away."""
    target = find_action(action)
    rig = find_armature(armature)
    at = number(frame, "frame")
    size = [int(number(width, "width")), int(number(height, "height"))]
    if view not in ("front", "behind", "side"):
        raise CommandError("view must be front, behind or side.")
    if facing not in FACINGS:
        raise CommandError(f"facing must be one of {', '.join(FACINGS)}.")
    if not all(16 <= length <= 4096 for length in size):
        raise CommandError("width and height must be between 16 and 4096.")
    picture = output_file(path, ".png")
    with showing(target, rig), picture_scene(*size) as scene:
        go_to(scene, at)
        scene.camera.matrix_world = eye_matrix(view, facing, middle_height(rig, scene))
        scene.render.filepath = str(picture)
        bpy.ops.render.render(write_still=True, scene=scene.name)
    return {"path": str(picture), "action": action, "frame": at, "view": view, "width": size[0], "height": size[1]}
