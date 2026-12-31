"""Run inside Blender: start a clean scene from an .fbx or .obj file. ARGS: path."""
from pathlib import Path

import bpy


def bring_in(path: str) -> int:
    """Import the file and return how many meshes it holds."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if Path(path).suffix.lower() == ".fbx":
        bpy.ops.wm.fbx_import(filepath=path)
    else:
        bpy.ops.wm.obj_import(filepath=path)
    for action in bpy.data.actions:
        action.use_fake_user = True
    return sum(item.type == "MESH" for item in bpy.data.objects)


RESULT = {"meshes": bring_in(ARGS["path"])}  # noqa: F821  ARGS is given by the engine.
