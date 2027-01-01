"""Helpers for scripts that run inside Blender: which objects make up the model."""
import bpy

from engine.export import model_meshes


def model_objects() -> tuple[bpy.types.Object | None, list[bpy.types.Object], list[str]]:
    """Return the armature or None, the model's meshes, and the names of meshes that are not part of it.

    With an armature the model is the shown meshes it deforms: other meshes, such as preview weapons, and hidden ones
    on the same armature, such as an older copy of the body, are left out. Without one, or when it deforms nothing,
    every mesh that is shown is the model.
    """
    meshes = [item for item in bpy.context.view_layer.objects if item.type == "MESH" and len(item.data.polygons) > 0]
    rigs = [item for item in bpy.context.view_layer.objects if item.type == "ARMATURE"]
    skinned = {rig.name: [mesh for mesh in model_meshes(rig) if mesh in meshes] for rig in rigs}
    rig = max(rigs, key=lambda item: len(skinned[item.name]), default=None)
    if rig is None or not skinned[rig.name]:
        return None, [mesh for mesh in meshes if mesh.visible_get()], [mesh.name for mesh in meshes if not mesh.visible_get()]
    mine = skinned[rig.name]
    return rig, mine, [mesh.name for mesh in meshes if mesh not in mine]
