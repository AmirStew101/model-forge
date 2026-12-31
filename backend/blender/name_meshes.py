"""Run inside Blender, after a GLB was imported: give the meshes the names of their nodes.

The importer names a skinned mesh after its mesh data and leaves an empty object with the node's name in its place. An
export would then lose the name the clips use.
ARGS: names, the node's name for each mesh data's name.
"""
import bpy


def name_meshes(names: dict[str, str]) -> list[str]:
    """Rename every mesh that has another name than its node and return the new names."""
    renamed = []
    for data_name, node_name in names.items():
        holders = [item for item in bpy.data.objects if item.type == "MESH" and item.data.name == data_name]
        if len(holders) != 1 or holders[0].name == node_name:
            continue
        placeholder = bpy.data.objects.get(node_name)
        if placeholder is not None and (placeholder.type != "EMPTY" or placeholder.children):
            continue
        if placeholder is not None:
            bpy.data.objects.remove(placeholder)
        holders[0].name = node_name
        renamed.append(node_name)
    return renamed


RESULT = name_meshes(ARGS["names"])  # noqa: F821  ARGS is given by the engine.
