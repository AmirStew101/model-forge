"""Read-only geometry audit for game models. Runs inside Blender.

Part of Model Forge.

Usage from a script inside Blender:

    import runpy
    ns = runpy.run_path(r"<this folder>/audit_mesh.py")
    result = ns["audit"](["Body", "Handle"])      # or ns["audit"]() for every mesh

Nothing in the scene is changed. Modifiers are evaluated, so the numbers
describe the mesh as it would export.

"triangles" is the count after triangulation, the number the game draws.
"triangle_faces", "quad_faces" and "ngons" count the faces as modelled, and
"mesh_islands" the separate connected pieces: one island in a model that should
have several parts means the parts are fused together.

A layer worn on another model (clothing, wraps, armour) is meant to lie against
it, and is often a single-faced open shell. Name such pairs so they are judged
as layers and not as accidents:

    result = ns["audit"](["Body", "Shirt"], worn={"Shirt": "Body"})

Their contact is then listed under "worn_pairs" for layers.py to measure, and
the layer's normals are left to layers.py too, because the inside-or-outside
test used here cannot tell which way an open shell should face.
"""

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

MERGE_DISTANCE = 1e-4      # vertices closer than this count as duplicates
ZERO_AREA      = 1e-10
SCALE_EPSILON  = 1e-4
CONTACT_GAP    = 1e-3      # parts closer than 1 mm count as touching
ROUND          = 4


def _round_vector(vector):
    return [round(value, ROUND) for value in vector]


def _mesh_objects(names):
    if names:
        missing = [name for name in names if name not in bpy.data.objects]
        if missing:
            raise ValueError("No such object(s): " + ", ".join(missing))
        objects = [bpy.data.objects[name] for name in names]
    else:
        objects = list(bpy.context.scene.objects)
    return [obj for obj in objects if obj.type == 'MESH']


def _world_bmesh(obj, depsgraph):
    """Evaluated mesh (modifiers applied) in world space."""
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


def _count_flipped_faces(bm):
    """Faces whose normal disagrees with a consistent outward recalculation."""
    copy = bm.copy()
    copy.faces.ensure_lookup_table()
    before = [face.normal.copy() for face in copy.faces]
    bmesh.ops.recalc_face_normals(copy, faces=copy.faces)
    flipped = sum(1 for face, normal in zip(copy.faces, before) if face.normal.dot(normal) < 0)
    copy.free()
    return flipped


def _count_islands(bm):
    """Separate connected pieces of the mesh. One means everything is fused together."""
    seen  = set()
    count = 0
    for start in bm.verts:
        if start.index in seen:
            continue
        count += 1
        seen.add(start.index)
        stack = [start]
        while stack:
            vert = stack.pop()
            for edge in vert.link_edges:
                other = edge.other_vert(vert)
                if other.index not in seen:
                    seen.add(other.index)
                    stack.append(other)
    return count


def _bounds(bm):
    if not bm.verts:
        return None
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    low  = Vector((min(xs), min(ys), min(zs)))
    high = Vector((max(xs), max(ys), max(zs)))
    return low, high


def _audit_object(obj, bm):
    faces     = bm.faces
    triangles = sum(len(face.verts) - 2 for face in faces)
    bounds    = _bounds(bm)
    scale     = obj.matrix_world.to_scale()
    tree      = BVHTree.FromBMesh(bm, epsilon=1e-5)

    report = {
        "vertices":            len(bm.verts),
        "faces":               len(faces),
        "triangles":           triangles,
        "triangle_faces":      sum(1 for face in faces if len(face.verts) == 3),
        "quad_faces":          sum(1 for face in faces if len(face.verts) == 4),
        "ngons":               sum(1 for face in faces if len(face.verts) > 4),
        "mesh_islands":        _count_islands(bm),
        "non_manifold_edges":  sum(1 for edge in bm.edges if not edge.is_manifold and not edge.is_boundary and not edge.is_wire),
        "open_boundary_edges": sum(1 for edge in bm.edges if edge.is_boundary),
        "loose_vertices":      sum(1 for vert in bm.verts if not vert.link_edges),
        "loose_edges":         sum(1 for edge in bm.edges if edge.is_wire),
        "zero_area_faces":     sum(1 for face in faces if face.calc_area() < ZERO_AREA),
        "duplicate_vertices":  len(bmesh.ops.find_doubles(bm, verts=bm.verts, dist=MERGE_DISTANCE)["targetmap"]),
        "flipped_faces":       _count_flipped_faces(bm),
        "self_intersecting_faces": len({index for pair in tree.overlap(tree) for index in pair}),
        "scale":               _round_vector(scale),
        "scale_applied":       all(abs(abs(value) - 1.0) < SCALE_EPSILON for value in scale),
        "negative_scale":      obj.matrix_world.determinant() < 0,
        "material_slots":      len(obj.material_slots),
        "empty_material_slots": sum(1 for slot in obj.material_slots if slot.material is None),
        "has_uv_map":          len(obj.data.uv_layers) > 0,
        "in_edit_mode":        obj.mode == 'EDIT',
    }

    if bounds:
        low, high = bounds
        origin = obj.matrix_world.translation
        report["size_xyz"]              = _round_vector(high - low)
        report["bounds_min"]            = _round_vector(low)
        report["bounds_max"]            = _round_vector(high)
        report["origin"]                = _round_vector(origin)
        report["origin_above_base"]     = round(origin.z - low.z, ROUND)

    problems = []
    if report["in_edit_mode"]:
        problems.append("object is in Edit Mode, so these numbers may be stale; switch to Object Mode and rerun")
    if report["non_manifold_edges"]:
        problems.append("edges shared by 3+ faces (interior faces or fused shells)")
    if report["loose_vertices"] or report["loose_edges"]:
        problems.append("loose vertices or edges that render nothing")
    if report["zero_area_faces"]:
        problems.append("zero-area faces (cause shading and normal-map glitches)")
    if report["duplicate_vertices"]:
        problems.append("duplicate vertices (unmerged seams show as shading splits)")
    if report["flipped_faces"]:
        problems.append(NORMALS_PROBLEM)
    if report["self_intersecting_faces"]:
        problems.append("faces pass through other faces of the same object")
    if report["negative_scale"]:
        problems.append("negative scale (exports inside-out)")
    elif not report["scale_applied"]:
        problems.append("scale not applied (bevels and exports come out distorted)")
    if report["empty_material_slots"]:
        problems.append("empty material slots")
    report["problems"] = problems
    return report, tree


def _boxes_touch(first, second):
    """True when two bounding boxes overlap or sit within CONTACT_GAP of each other."""
    return all(first[0][axis] - CONTACT_GAP <= second[1][axis] and second[0][axis] - CONTACT_GAP <= first[1][axis] for axis in range(3))


def _is_worn_pair(first, second, worn):
    """True when one of the two objects is declared as a layer worn on the other."""
    for layer, base in worn.items():
        bases = [base] if isinstance(base, str) else list(base)
        if (layer == first and second in bases) or (layer == second and first in bases):
            return True
    return False


def _contact_report(trees, boxes, worn):
    """Which separate objects pass through each other, and which touch nothing.

    Parts resting flush against each other share no crossing faces, so contact
    also counts when their bounding boxes meet. A layer and the base it is worn
    on are listed apart: lying against each other is what they are for.
    """
    names        = list(trees)
    intersecting = []
    worn_pairs   = []
    touching     = {name: False for name in names}
    for index, first in enumerate(names):
        for second in names[index + 1:]:
            pairs = trees[first].overlap(trees[second])
            if pairs and _is_worn_pair(first, second, worn):
                worn_pairs.append({"objects": [first, second], "face_pairs": len(pairs)})
            elif pairs:
                intersecting.append({"objects": [first, second], "face_pairs": len(pairs)})
            if pairs or _boxes_touch(boxes[first], boxes[second]):
                touching[first]  = True
                touching[second] = True
    isolated = [name for name, touches in touching.items() if not touches] if len(names) > 1 else []
    return intersecting, worn_pairs, isolated


NORMALS_PROBLEM = "inconsistent normals (flipped faces vanish in a game, which does not draw the back of a face)"


def audit(names=None, worn=None):
    """Audit the named mesh objects, or every mesh in the scene when names is None.

    worn maps each layer's name to the object, or list of objects, it is worn on.
    """
    worn      = worn or {}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects   = _mesh_objects(names)
    reports   = {}
    trees     = {}
    boxes     = {}
    low_all   = None
    high_all  = None

    for obj in objects:
        bm = _world_bmesh(obj, depsgraph)
        report, tree = _audit_object(obj, bm)
        bounds = _bounds(bm)
        bm.free()
        reports[obj.name] = report
        if bounds:
            trees[obj.name] = tree
        if bounds:
            low, high = bounds
            boxes[obj.name] = bounds
            low_all  = low.copy()  if low_all  is None else Vector(map(min, low_all, low))
            high_all = high.copy() if high_all is None else Vector(map(max, high_all, high))

    for layer in worn:
        report = reports.get(layer)
        if report and NORMALS_PROBLEM in report["problems"]:
            report["problems"].remove(NORMALS_PROBLEM)
            report["notes"] = ["worn layer: check which way its faces point with layers.py, not with flipped_faces"]

    intersecting, worn_pairs, isolated = _contact_report(trees, boxes, worn)
    summary = {
        "objects":          len(reports),
        "total_triangles":  sum(report["triangles"] for report in reports.values()),
        "objects_with_problems": [name for name, report in reports.items() if report["problems"]],
        "intersecting_objects":  intersecting,
        "worn_pairs":            worn_pairs,
        "objects_touching_nothing": isolated,
    }
    if low_all is not None:
        summary["total_size_xyz"] = _round_vector(high_all - low_all)
        summary["lowest_point_z"] = round(low_all.z, ROUND)

    return {"summary": summary, "objects": reports}
