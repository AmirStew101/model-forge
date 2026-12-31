"""What a GLB holds besides its clips: its meshes and its bones, without reading their data."""
from pathlib import Path
from typing import Any

import numpy as np

from backend.common import named
from backend.glb import Glb

# How far a bone's rest pose may differ and still be the same.
REST_MOVED = 1e-4


def triangles_of(doc: dict[str, Any], mesh: dict[str, Any]) -> int:
    """The number of triangles a mesh draws."""
    drawn = [entry.get("indices", entry["attributes"]["POSITION"]) for entry in mesh["primitives"]]
    return sum(doc["accessors"][accessor]["count"] // 3 for accessor in drawn)


def describe_nodes(path: Path) -> dict[str, dict[str, Any]]:
    """Every named node of a GLB: whether it is a mesh or a bone, its triangles, its shape keys and its rest pose."""
    with Glb(path) as glb:
        doc = glb.doc
    joints = {joint for skin in doc.get("skins", []) for joint in skin["joints"]}
    found = {}
    for number, node in enumerate(doc["nodes"]):
        mesh = doc["meshes"][node["mesh"]] if "mesh" in node else None
        turn = np.array(node.get("rotation", [0, 0, 0, 1]), dtype=np.float64)
        rest = [*node.get("translation", [0, 0, 0]), *(turn if turn[3] >= 0 else -turn), *node.get("scale", [1, 1, 1])]
        found[node.get("name", str(number))] = {
            "is_mesh": mesh is not None,
            "is_joint": number in joints,
            "triangles": triangles_of(doc, mesh) if mesh else 0,
            "shapes": len(mesh["primitives"][0].get("targets", [])) if mesh else 0,
            "rest": np.array(rest, dtype=np.float64),
        }
    return found


def mesh_nodes(path: Path) -> dict[str, str]:
    """The name of the node that shows each mesh, by the mesh's own name; a mesh shown twice is left out."""
    with Glb(path) as glb:
        doc = glb.doc
    shown = [(doc["meshes"][node["mesh"]].get("name"), node.get("name")) for node in doc["nodes"] if "mesh" in node]
    names = [mesh for mesh, _node in shown]
    return {mesh: node for mesh, node in shown if mesh and node and names.count(mesh) == 1}


def moved_bones(before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]) -> list[str]:
    """The bones that both models have and whose rest pose differs."""
    return [
        name for name, node in sorted(before.items())
        if node["is_joint"] and name in after and np.abs(node["rest"] - after[name]["rest"]).max() > REST_MOVED
    ]


def behind_the_glb(glb: Path, from_blend: Path) -> list[str]:
    """Say where a Blender file, by the GLB exported from it, does not match the delivered GLB; empty when it does."""
    delivered, blend = describe_nodes(glb), describe_nodes(from_blend)
    found = []
    meshes = {name for name, node in delivered.items() if node["is_mesh"]}
    in_blend = {name for name, node in blend.items() if node["is_mesh"]}
    if meshes - in_blend:
        found.append(f"The Blender file lacks these meshes: {named(sorted(meshes - in_blend))}.")
    if in_blend - meshes:
        found.append(f"The Blender file has meshes that the GLB does not: {named(sorted(in_blend - meshes))}.")
    for key, what in (("shapes", "shape keys"), ("triangles", "triangles")):
        differing = [
            f"{name} ({blend[name][key]} against {delivered[name][key]})"
            for name in sorted(meshes & in_blend)
            if blend[name][key] != delivered[name][key]
        ]
        if differing:
            found.append(f"The Blender file does not have the GLB's number of {what}: {named(differing)}.")
    joints = {name for name, node in delivered.items() if node["is_joint"]}
    if joints - blend.keys():
        found.append(f"The Blender file lacks these bones: {named(sorted(joints - blend.keys()))}.")
    moved = moved_bones(delivered, blend)
    if moved:
        found.append(f"The rest pose in the Blender file is not the GLB's: {named(moved)}.")
    return found
