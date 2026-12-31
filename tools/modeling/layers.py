"""Check a layer that is worn on another model: clothing, wraps, armour, a glove on a hand.

Part of Model Forge.

Runs inside Blender, read-only. Usage from a script inside Blender:

    import runpy
    ns = runpy.run_path(r"<this folder>/layers.py")
    result = ns["check"]([
        {"layer": "Shirt",  "base": "Body",             "min_gap": 0.0005, "max_gap": 0.004},
        {"layer": "Jacket", "base": ["Body", "Shirt"],  "min_gap": 0.0005, "max_gap": 0.006},
    ])

"base" is the object the layer sits on, or a list of objects when the layer sits
on top of other layers as well. Gaps are in metres, measured from each layer
vertex to the nearest point of the base, along the base's outward normal:

    gap > max_gap     the layer hovers there
    0 <= gap < min_gap    the layer is close enough to flicker against the base
    gap < 0           the layer is under the base's surface (buried)

Three results matter more than the raw gaps:

    hovering        share of the layer further than max_gap. A few loose ends
                    are fine; a large share means the layer floats.
    buried          layer vertices under the base. Shallow ones are clipping.
                    Deep ones (deeper than "reach") are usually on purpose,
                    such as a cuff that runs on through the hand.
    base_showing    points of the base that have the layer beneath them and
                    nothing above them: the base pokes through. This is the
                    fault a viewer actually sees. A point the base itself
                    covers, such as a fingertip pressed into a closed palm, is
                    not counted: nothing outside can see it.

Modifiers are evaluated, so the numbers describe the meshes as they would export.
"""

import bpy
import bmesh
from mathutils.bvhtree import BVHTree

DEFAULT_MIN_GAP   = 0.0003   # closer than this and the two surfaces flicker
DEFAULT_MAX_GAP   = 0.005    # further than this reads as floating at arm's length
DEFAULT_REACH     = 0.003    # how deep the layer may dip before it counts as buried on purpose
DEFAULT_COVER     = 0.02     # how far above a base point the layer may be and still cover it
HOVER_SHARE_LIMIT = 0.05     # more than 5% of the layer past max_gap is reported as a problem
RAY_START         = 1e-4     # step off a surface before casting from it
ROUND             = 5


def _names(value):
    return [value] if isinstance(value, str) else list(value)


def _world_bmesh(names, depsgraph):
    """One world-space mesh holding every named object, modifiers applied."""
    joined = bmesh.new()
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'MESH':
            raise ValueError("No such mesh object: " + name)
        evaluated = obj.evaluated_get(depsgraph)
        mesh      = evaluated.to_mesh()
        part      = bmesh.new()
        part.from_mesh(mesh)
        evaluated.to_mesh_clear()
        part.transform(obj.matrix_world)
        temp = bpy.data.meshes.new("_layers_temp")
        part.to_mesh(temp)
        part.free()
        joined.from_mesh(temp)
        bpy.data.meshes.remove(temp)
    joined.verts.ensure_lookup_table()
    joined.faces.ensure_lookup_table()
    joined.normal_update()
    return joined


def _percentile(sorted_values, fraction):
    if not sorted_values:
        return None
    index = min(len(sorted_values) - 1, int(len(sorted_values) * fraction))
    return sorted_values[index]


def _signed_gaps(layer_bm, base_tree):
    """Distance of every layer vertex from the base, negative when under its surface."""
    gaps = []
    for vertex in layer_bm.verts:
        location, normal, _index, _distance = base_tree.find_nearest(vertex.co)
        if location is None:
            continue
        gaps.append((vertex.co - location).dot(normal))
    return gaps


def _base_showing(base_bm, layer_tree, base_tree, reach, cover):
    """Base points with the layer beneath them and nothing, layer or base, above them."""
    count   = 0
    deepest = 0.0
    for vertex in base_bm.verts:
        normal = vertex.normal
        if normal.length < 0.5:
            continue
        beneath = layer_tree.ray_cast(vertex.co - normal * RAY_START, -normal, reach)
        if beneath[0] is None:
            continue
        above = layer_tree.ray_cast(vertex.co + normal * RAY_START, normal, cover)
        if above[0] is not None:
            continue
        if base_tree.ray_cast(vertex.co + normal * (RAY_START * 5), normal, cover)[0] is not None:
            continue
        count  += 1
        deepest = max(deepest, beneath[3])
    return count, deepest


def _faces_facing_base(layer_bm, base_tree):
    """Layer faces whose normal points at the base: they vanish under backface culling."""
    count = 0
    for face in layer_bm.faces:
        centre = face.calc_center_median()
        location, _normal, _index, _distance = base_tree.find_nearest(centre)
        if location is None:
            continue
        outward = centre - location
        if outward.length > 1e-6 and face.normal.dot(outward) < 0:
            count += 1
    return count


def _check_pair(entry, depsgraph):
    layer_name = entry["layer"]
    base_names = _names(entry["base"])
    min_gap    = entry.get("min_gap", DEFAULT_MIN_GAP)
    max_gap    = entry.get("max_gap", DEFAULT_MAX_GAP)
    reach      = entry.get("reach", DEFAULT_REACH)
    cover      = entry.get("cover", DEFAULT_COVER)

    layer_obj    = bpy.data.objects[layer_name]
    materials    = [slot.material for slot in layer_obj.material_slots if slot.material]
    double_sided = bool(materials) and all(not material.use_backface_culling for material in materials)

    layer_bm   = _world_bmesh([layer_name], depsgraph)
    base_bm    = _world_bmesh(base_names, depsgraph)
    layer_tree = BVHTree.FromBMesh(layer_bm)
    base_tree  = BVHTree.FromBMesh(base_bm)

    gaps = sorted(_signed_gaps(layer_bm, base_tree))
    if not gaps:
        layer_bm.free()
        base_bm.free()
        raise ValueError("Nothing to measure between " + layer_name + " and " + ", ".join(base_names))

    total           = len(gaps)
    hovering        = sum(1 for gap in gaps if gap > max_gap)
    too_close       = sum(1 for gap in gaps if 0 <= gap < min_gap)
    buried_shallow  = sum(1 for gap in gaps if -reach <= gap < 0)
    buried_deep     = sum(1 for gap in gaps if gap < -reach)
    showing, depth  = _base_showing(base_bm, layer_tree, base_tree, reach, cover)
    facing_base     = _faces_facing_base(layer_bm, base_tree)
    crossing        = len(layer_tree.overlap(base_tree))
    layer_bm.free()
    base_bm.free()

    report = {
        "layer":    layer_name,
        "base":     base_names,
        "vertices": total,
        "gap": {
            "min":    round(gaps[0], ROUND),
            "median": round(_percentile(gaps, 0.5), ROUND),
            "p95":    round(_percentile(gaps, 0.95), ROUND),
            "max":    round(gaps[-1], ROUND),
        },
        "hovering_vertices":       hovering,
        "hovering_share":          round(hovering / total, 3),
        "too_close_vertices":      too_close,
        "buried_shallow_vertices": buried_shallow,
        "buried_deep_vertices":    buried_deep,
        "base_showing_points":     showing,
        "base_showing_deepest":    round(depth, ROUND),
        "faces_facing_base":       facing_base,
        "double_sided_material":   double_sided,
        "crossing_face_pairs":     crossing,
    }

    problems = []
    if showing:
        problems.append("the base shows through the layer at {:d} points (up to {:.1f} mm proud)".format(showing, depth * 1000))
    if buried_shallow:
        problems.append("{:d} layer vertices sit just under the base's surface (clipping)".format(buried_shallow))
    if hovering / total > HOVER_SHARE_LIMIT:
        problems.append("{:.0f}% of the layer is further than {:.1f} mm from the base (hovering)".format(hovering / total * 100, max_gap * 1000))
    if too_close:
        problems.append("{:d} layer vertices are closer than {:.2f} mm to the base (will flicker)".format(too_close, min_gap * 1000))
    if facing_base and not double_sided:
        problems.append("{:d} layer faces point at the base and the material culls back faces, so they are invisible".format(facing_base))
    report["problems"] = problems

    notes = []
    if facing_base and double_sided:
        notes.append("{:d} layer faces point at the base; they still draw because the layer's materials are double-sided".format(facing_base))
    if buried_deep:
        notes.append("{:d} layer vertices are buried deeper than {:.1f} mm; fine if that part passes through the base on purpose".format(buried_deep, reach * 1000))
    if hovering and hovering / total <= HOVER_SHARE_LIMIT:
        notes.append("{:d} layer vertices hang further than {:.1f} mm out; fine for loose ends".format(hovering, max_gap * 1000))
    report["notes"] = notes
    return report


def check(pairs):
    """Check every {"layer", "base", ...} entry and return one report per layer."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    reports   = [_check_pair(entry, depsgraph) for entry in pairs]
    return {
        "all_clear": not any(report["problems"] for report in reports),
        "layers":    reports,
    }
