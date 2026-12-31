"""Test how a rigged model deforms in a set of poses. Runs inside Blender.

Part of Model Forge.

A mesh can look right at rest and tear, pinch or poke through its clothing the
moment it bends. This script puts the rig into each test pose, measures the
result, and puts the rig back exactly as it was.

Usage from a script inside Blender:

    import runpy
    ns = runpy.run_path(r"<this folder>/deform.py")
    result = ns["check"](
        armature="Rig",
        meshes=["Body", "Shirt"],
        poses={
            "fist":  {"index_01": (80, 0, 0), "index_02": (90, 0, 0), "index_03": (60, 0, 0)},
            "elbow": {"forearm": (90, 0, 0)},
        },
        worn=[{"layer": "Shirt", "base": "Body"}],
    )

A pose maps bone names to rotations in degrees (XYZ euler, in the bone's own
axes, added to the rest pose). Bones a pose does not name stay at rest.

For every pose and every mesh the report gives:

    flew_off            vertices that moved further than any bone did: a wrong
                        or missing weight
    stretched_share     share of edges more than "stretch_limit" times their
                        rest length: tearing, or a part left behind
    collapsed_share     share of edges under "collapse_limit" of their rest
                        length: a joint that pinches flat
    new_crossing_faces  face pairs that pass through each other in the pose, did
                        not at rest, and can be seen: crumpling, or one part
                        driven through another
    hidden_crossing_faces  the same, but buried inside a closed fold (the inside
                        of a clenched knuckle, a bent elbow) where something
                        covers both faces. Every skinned mesh does this and
                        nothing outside can see it, so it is reported and not
                        counted as a fault

and for every worn pair the layers.py numbers in that pose, next to the same
numbers at rest, so skin that starts showing through cloth at a bent joint is
caught.

Limits can be changed with the "limits" argument, for example
limits={"stretch_limit": 2.0}. The pose is restored even if a check fails.
"""

import os
import runpy
from math import radians

import bpy
import bmesh
from mathutils import Euler
from mathutils.bvhtree import BVHTree

DEFAULT_LIMITS = {
    "stretch_limit":       1.8,     # an edge longer than 1.8 times its rest length is torn or left behind
    "collapse_limit":      0.35,    # an edge shorter than 35% of its rest length has pinched flat
    "edge_share_limit":    0.01,    # more than 1% of a mesh's edges past either limit is a fault
    "fly_off_factor":      1.25,    # a vertex may move this many times further than the furthest bone
    "fly_off_floor":       0.005,   # ...plus 5 mm, so small poses do not flag rounding
    "crossing_share_limit": 0.02,   # new crossing face pairs, as a share of the mesh's faces
    "showing_increase_limit": 5,    # extra base points showing through a worn layer, against rest
    "exposure_reach":      0.03,    # a face with something within 3 cm in front of it counts as covered
}
ROUND = 4


def _evaluated_bmesh(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh      = evaluated.to_mesh()
    bm        = bmesh.new()
    bm.from_mesh(mesh)
    evaluated.to_mesh_clear()
    bm.transform(obj.matrix_world)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    return bm


def _is_exposed(face, cover_trees, reach):
    """True when nothing lies in front of the face: it can be seen from outside."""
    centre = face.calc_center_median()
    start  = centre + face.normal * 2e-4
    for tree in cover_trees:
        if tree.ray_cast(start, face.normal, reach)[0] is not None:
            return False
    return True


def _snapshot(obj, depsgraph, cover_trees=None, reach=0.03):
    """Vertex positions, edge lengths and crossing face pairs of a mesh as it stands now.

    Crossing pairs are split into those with at least one face that can be seen
    and those buried where every face involved is covered by something.
    """
    bm        = _evaluated_bmesh(obj, depsgraph)
    bm.normal_update()
    positions = [vertex.co.copy() for vertex in bm.verts]
    lengths   = [edge.calc_length() for edge in bm.edges]
    tree      = BVHTree.FromBMesh(bm, epsilon=1e-6)
    covers    = [tree] + list(cover_trees or [])
    crossing  = set()
    hidden    = set()
    exposed   = {}
    for first, second in tree.overlap(tree):
        if first >= second:
            continue
        if set(bm.faces[first].verts) & set(bm.faces[second].verts):
            continue
        for index in (first, second):
            if index not in exposed:
                exposed[index] = _is_exposed(bm.faces[index], covers, reach)
        if exposed[first] or exposed[second]:
            crossing.add((first, second))
        else:
            hidden.add((first, second))
    faces = len(bm.faces)
    bm.free()
    return {"positions": positions, "lengths": lengths, "crossing": crossing, "hidden": hidden, "faces": faces}


def _cover_trees(objects, depsgraph, skip):
    """Search trees of every checked mesh except one, to test what covers that one's faces."""
    trees = []
    for obj in objects:
        if obj is skip:
            continue
        bm = _evaluated_bmesh(obj, depsgraph)
        trees.append(BVHTree.FromBMesh(bm, epsilon=1e-6))
        bm.free()
    return trees


def _bone_points(armature):
    points = []
    for bone in armature.pose.bones:
        points.append(armature.matrix_world @ bone.head)
        points.append(armature.matrix_world @ bone.tail)
    return points


def _store_pose(armature):
    return {bone.name: (bone.rotation_mode, bone.rotation_euler.copy(), bone.rotation_quaternion.copy(),
                        bone.location.copy(), bone.scale.copy()) for bone in armature.pose.bones}


def _restore_pose(armature, stored):
    for bone in armature.pose.bones:
        mode, euler, quaternion, location, scale = stored[bone.name]
        bone.rotation_mode       = mode
        bone.rotation_euler      = euler
        bone.rotation_quaternion = quaternion
        bone.location            = location
        bone.scale               = scale


def _rest_pose(armature):
    for bone in armature.pose.bones:
        bone.rotation_mode  = 'XYZ'
        bone.rotation_euler = Euler((0.0, 0.0, 0.0))
        bone.location       = (0.0, 0.0, 0.0)
        bone.scale          = (1.0, 1.0, 1.0)


def _apply_pose(armature, pose):
    _rest_pose(armature)
    missing = []
    for name, degrees in pose.items():
        bone = armature.pose.bones.get(name)
        if bone is None:
            missing.append(name)
            continue
        bone.rotation_euler = Euler(tuple(radians(value) for value in degrees), 'XYZ')
    return missing


def _update():
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def _layer_numbers(layers_check, worn):
    if not worn:
        return {}
    numbers = {}
    for report in layers_check(worn)["layers"]:
        numbers[report["layer"]] = {
            "base_showing_points":     report["base_showing_points"],
            "buried_shallow_vertices": report["buried_shallow_vertices"],
            "hovering_share":          report["hovering_share"],
        }
    return numbers


def _compare(rest, posed, bone_move, limits):
    moves     = [(now - before).length for now, before in zip(posed["positions"], rest["positions"])]
    allowed   = bone_move * limits["fly_off_factor"] + limits["fly_off_floor"]
    flew_off  = sum(1 for move in moves if move > allowed)
    ratios    = [now / before for now, before in zip(posed["lengths"], rest["lengths"]) if before > 1e-9]
    edges     = max(1, len(ratios))
    stretched = sum(1 for ratio in ratios if ratio > limits["stretch_limit"])
    collapsed = sum(1 for ratio in ratios if ratio < limits["collapse_limit"])
    was_there = rest["crossing"] | rest["hidden"]
    new_cross = len(posed["crossing"] - was_there)
    new_hide  = len(posed["hidden"] - was_there)
    return {
        "largest_vertex_move":  round(max(moves, default=0.0), ROUND),
        "flew_off":             flew_off,
        "largest_stretch":      round(max(ratios, default=1.0), 2),
        "stretched_share":      round(stretched / edges, 4),
        "collapsed_share":      round(collapsed / edges, 4),
        "new_crossing_faces":   new_cross,
        "new_crossing_share":   round(new_cross / max(1, posed["faces"]), 4),
        "hidden_crossing_faces": new_hide,
    }


def _problems(mesh_name, numbers, limits):
    problems = []
    if numbers["flew_off"]:
        problems.append("{:s}: {:d} vertices moved further than any bone (wrong or missing weights)".format(mesh_name, numbers["flew_off"]))
    if numbers["stretched_share"] > limits["edge_share_limit"]:
        problems.append("{:s}: {:.1f}% of edges stretched past {:.1f}x (tearing, or a part left behind)".format(mesh_name, numbers["stretched_share"] * 100, limits["stretch_limit"]))
    if numbers["collapsed_share"] > limits["edge_share_limit"]:
        problems.append("{:s}: {:.1f}% of edges collapsed under {:.0f}% of their length (the joint pinches flat)".format(mesh_name, numbers["collapsed_share"] * 100, limits["collapse_limit"] * 100))
    if numbers["new_crossing_share"] > limits["crossing_share_limit"]:
        problems.append("{:s}: {:d} new face pairs pass through each other where they can be seen (crumpling, or a part driven through another)".format(mesh_name, numbers["new_crossing_faces"]))
    return problems


def check(armature, meshes, poses, worn=None, limits=None):
    """Put the rig into each pose, measure every mesh, and restore the rig."""
    settings = dict(DEFAULT_LIMITS)
    settings.update(limits or {})

    rig = bpy.data.objects.get(armature)
    if rig is None or rig.type != 'ARMATURE':
        raise ValueError("No such armature: " + str(armature))
    objects = []
    for name in meshes:
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'MESH':
            raise ValueError("No such mesh object: " + name)
        objects.append(obj)

    layers_check = None
    if worn:
        layers_check = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "layers.py"))["check"]

    stored  = _store_pose(rig)
    reports = {}
    try:
        _rest_pose(rig)
        depsgraph   = _update()
        reach       = settings["exposure_reach"]
        rest        = {obj.name: _snapshot(obj, depsgraph, _cover_trees(objects, depsgraph, obj), reach) for obj in objects}
        rest_bones  = _bone_points(rig)
        rest_layers = _layer_numbers(layers_check, worn)

        for pose_name, pose in poses.items():
            missing    = _apply_pose(rig, pose)
            depsgraph  = _update()
            bone_move  = max(((now - before).length for now, before in zip(_bone_points(rig), rest_bones)), default=0.0)
            report     = {"largest_bone_move": round(bone_move, ROUND), "meshes": {}, "problems": []}
            if missing:
                report["problems"].append("pose names bones the rig does not have: " + ", ".join(missing))
            for obj in objects:
                posed   = _snapshot(obj, depsgraph, _cover_trees(objects, depsgraph, obj), reach)
                numbers = _compare(rest[obj.name], posed, bone_move, settings)
                report["meshes"][obj.name] = numbers
                report["problems"] += _problems(obj.name, numbers, settings)
            posed_layers = _layer_numbers(layers_check, worn)
            if posed_layers:
                report["worn"] = {}
                for layer, posed in posed_layers.items():
                    at_rest = rest_layers[layer]
                    report["worn"][layer] = {"rest": at_rest, "posed": posed}
                    extra = posed["base_showing_points"] - at_rest["base_showing_points"]
                    if extra > settings["showing_increase_limit"]:
                        report["problems"].append("{:s}: the base shows through at {:d} more points than at rest".format(layer, extra))
            reports[pose_name] = report
    finally:
        _restore_pose(rig, stored)
        _update()

    return {
        "all_clear": not any(report["problems"] for report in reports.values()),
        "limits":    settings,
        "poses":     reports,
    }
