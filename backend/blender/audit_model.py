"""Run inside Blender: measure the model. ARGS: scripts, the folder of the modeling scripts; weld, whether vertices that
a GLB splits at its seams are joined first; poses, the test poses by name, or nothing.

The geometry is measured by audit_mesh.py and the poses by deform.py, both in tools/modeling. Textures, skin and
sizes are measured here. Lengths are in metres, in the GLB's axes: Y up.
"""
import runpy
from pathlib import Path
from typing import Any

import bmesh
import bpy
from model_scene import model_objects

WELD_DISTANCE = 1e-5
LEAST_WEIGHT = 1e-4


def weld(meshes: list[bpy.types.Object]) -> None:
    """Join the vertices that lie on one spot, in memory only."""
    for item in meshes:
        if item.data.shape_keys:
            continue
        shape = bmesh.new()
        shape.from_mesh(item.data)
        bmesh.ops.remove_doubles(shape, verts=shape.verts, dist=WELD_DISTANCE)
        shape.to_mesh(item.data)
        shape.free()


def show_as_delivered(item: bpy.types.Object, keep_armature: bool) -> None:
    """Show a mesh as its GLB has it, in memory only: at its base shape, without the modifiers an export leaves out."""
    item.hide_viewport = False
    item.hide_set(False)
    if item.data.shape_keys:
        item.active_shape_key_index = 0
        item.show_only_shape_key = True
    for modifier in item.modifiers:
        modifier.show_viewport = keep_armature and modifier.type == "ARMATURE"


def in_glb_axes(point: list[float]) -> list[float]:
    """A point with Y up, as the GLB has it."""
    x, y, z = point
    return [x, z, -y]


def bounds_of(report: dict[str, Any]) -> list[list[float]] | None:
    """The lowest and highest corner of a mesh in the GLB's axes."""
    if "bounds_min" not in report:
        return None
    first, second = in_glb_axes(report["bounds_min"]), in_glb_axes(report["bounds_max"])
    return [[min(pair) for pair in zip(first, second)], [max(pair) for pair in zip(first, second)]]


def images_in(tree: bpy.types.NodeTree | None, seen: set[str]) -> list[bpy.types.Image]:
    """Every image a material's nodes use, also inside node groups."""
    if tree is None or tree.name in seen:
        return []
    seen.add(tree.name)
    found = []
    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            found.append(node.image)
        elif node.type == "GROUP":
            found += images_in(node.node_tree, seen)
    return found


def materials_of(item: bpy.types.Object) -> list[bpy.types.Material]:
    """The materials on an object."""
    return [slot.material for slot in item.material_slots if slot.material is not None]


def describe_textures(meshes: list[bpy.types.Object]) -> list[dict[str, Any]]:
    """Every texture, its size and the meshes that use it."""
    found: dict[str, dict[str, Any]] = {}
    for item in meshes:
        for material in materials_of(item):
            for image in images_in(material.node_tree, set()):
                row = {"name": image.name, "width": image.size[0], "height": image.size[1], "used_by": []}
                users = found.setdefault(image.name, row)["used_by"]
                if item.name not in users:
                    users.append(item.name)
    return list(found.values())


def describe_skin(rig: bpy.types.Object, meshes: list[bpy.types.Object]) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """How the meshes follow the bones: the numbers, and the bones that carry each mesh."""
    deforming = {bone.name for bone in rig.data.bones if bone.use_deform}
    unweighted, most = 0, 0
    carried: dict[str, list[str]] = {}
    for item in meshes:
        names = {group.index: group.name for group in item.vertex_groups if group.name in deforming}
        used = set()
        for vertex in item.data.vertices:
            bones = [names[entry.group] for entry in vertex.groups if entry.group in names and entry.weight > LEAST_WEIGHT]
            used.update(bones)
            most = max(most, len(bones))
            unweighted += not bones
        carried[item.name] = sorted(used)
    idle = sorted(deforming - {name for names in carried.values() for name in names})
    return {"unweighted_vertices": unweighted, "max_influences": most, "bones_with_no_weight": idle}, carried


def audit_model(scripts: str, should_weld: bool, poses: dict[str, Any] | None) -> dict[str, Any]:
    """Measure everything and return the raw numbers; the back end turns them into findings."""
    rig, meshes, left_out = model_objects()
    if not meshes:
        raise ValueError("the file has no mesh to measure")
    for item in meshes:
        show_as_delivered(item, False)
    if should_weld:
        weld(meshes)
    bpy.context.view_layer.update()
    names = [item.name for item in meshes]
    measured = runpy.run_path(str(Path(scripts) / "audit_mesh.py"))["audit"](names)
    skin, carried = describe_skin(rig, meshes) if rig else (None, {})
    rows = []
    for item in meshes:
        report = measured["objects"][item.name]
        rows.append({
            **report,
            "name": item.name,
            "materials": [material.name for material in materials_of(item)],
            "has_texture": any(images_in(material.node_tree, set()) for material in materials_of(item)),
            "bounds": bounds_of(report),
            "bones": carried.get(item.name, []),
        })
    deform = None
    if poses and rig is not None:
        for item in meshes:
            show_as_delivered(item, True)
        check = runpy.run_path(str(Path(scripts) / "deform.py"))["check"]
        deform = check(armature=rig.name, meshes=names, poses=poses)
    shapes = {item.name: len(item.data.shape_keys.key_blocks) - 1 for item in meshes if item.data.shape_keys}
    skeleton = None
    if rig is not None:
        bones = rig.data.bones
        skeleton = {"bones": len(bones), "deform_bones": sum(bone.use_deform for bone in bones)}
    return {
        "meshes": rows,
        "textures": describe_textures(meshes),
        "skeleton": skeleton,
        "skin": skin,
        "shape_keys": shapes,
        "left_out": left_out,
        "deform": deform,
    }


RESULT = audit_model(ARGS["scripts"], ARGS["weld"], ARGS["poses"])  # noqa: F821  ARGS is given by the engine.
