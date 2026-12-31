"""Run inside Blender: write the whole model as a GLB. ARGS: path; clips, whether its actions are written too."""
import bpy
from model_scene import model_objects

from engine.export import PIPELINE_SETTINGS, export_glb, moves_bones, only_selected
from engine.registry import CommandError


def write_model(path: str, clips: bool) -> dict[str, object]:
    """Export the model, with its actions when wanted and when it has a rig to play them on."""
    rig, meshes, left_out = model_objects()
    if not meshes:
        raise CommandError("The file has no mesh to show.")
    if clips and rig is not None and any(moves_bones(action) for action in bpy.data.actions):
        export_glb(path, armature=rig.name, shape_keys=True)
        return {"left_out": left_out, "clips": True}
    settings = {**PIPELINE_SETTINGS, "export_animations": False, "use_selection": True}
    with only_selected([*([rig] if rig else []), *meshes]):
        bpy.ops.export_scene.gltf(filepath=path, **settings)
    return {"left_out": left_out, "clips": False}


RESULT = write_model(ARGS["path"], ARGS["clips"])  # noqa: F821  ARGS is given by the engine.
