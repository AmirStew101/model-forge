"""Run inside Blender by make_sample.py: build the sample character, its clips and its hammer.

ARGS: folder, where hammer.glb goes. RESULT holds what the events file needs. The character is a simple figure made of
separate blocks, one on each bone. It faces -Y, which is +Z in the GLB, and is 1.75 m tall.
"""
from math import cos, pi, radians, sin

import bpy
from mathutils import Matrix, Quaternion, Vector

FPS = 24
# Every bone: its parent, where it starts and ends, and how wide and deep its block is (0: no block).
BONES = {
    "root": (None, (0, 0, 0), (0, 0, 0.15), 0, 0),
    "pelvis": ("root", (0, 0, 0.92), (0, 0, 1.04), 0.30, 0.19),
    "spine": ("pelvis", (0, 0, 1.04), (0, 0, 1.21), 0.25, 0.16),
    "chest": ("spine", (0, 0, 1.21), (0, 0, 1.45), 0.35, 0.21),
    "neck": ("chest", (0, 0, 1.45), (0, 0, 1.52), 0.10, 0.10),
    "head": ("neck", (0, 0, 1.52), (0, 0, 1.75), 0.18, 0.20),
}
SIDE_BONES = {
    "upper_arm": ("chest", (0.215, 0, 1.40), (0.47, 0, 1.40), 0.085, 0.085),
    "forearm": ("upper_arm", (0.47, 0, 1.40), (0.70, 0, 1.40), 0.07, 0.07),
    "hand": ("forearm", (0.70, 0, 1.40), (0.82, 0, 1.40), 0.075, 0.045),
    "thigh": ("pelvis", (0.10, 0, 0.92), (0.10, -0.012, 0.51), 0.13, 0.13),
    "shin": ("thigh", (0.10, -0.012, 0.51), (0.10, 0.012, 0.10), 0.10, 0.10),
    "foot": ("shin", (0.10, 0.012, 0.10), (0.10, -0.10, 0.04), 0.09, 0.075),
    "toe": ("foot", (0.10, -0.10, 0.04), (0.10, -0.18, 0.04), 0.09, 0.075),
}
for side_name, (parent, head, tail, wide, deep) in SIDE_BONES.items():
    for side, sign in (("L", 1), ("R", -1)):
        above = parent if parent in ("chest", "pelvis") else f"{parent}.{side}"
        BONES[f"{side_name}.{side}"] = (above, (head[0] * sign, *head[1:]), (tail[0] * sign, *tail[1:]), wide, deep)
LEGS = ["root", "pelvis"] + [f"{name}.{side}" for side in "LR" for name in ("thigh", "shin", "foot", "toe")]
UPPER = [name for name in BONES if name not in LEGS]
# The palette: where each colour is on the texture, from the left.
COLORS = {"body": (0.24, 0.36, 0.50), "limbs": (0.55, 0.62, 0.70), "ends": (0.88, 0.52, 0.22), "head": (0.86, 0.80, 0.70)}
STEP = 0.20
WALK_FRAMES = 24
WALK_SPEED = 2 * STEP / (WALK_FRAMES / 2 / FPS)
ANKLE = 0.10

Turns = dict[str, Quaternion]


def about(axis: str, degrees: float) -> Quaternion:
    """A turn about one of the world's axes."""
    return Quaternion({"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis], radians(degrees))


def ease(part: float) -> float:
    """A soft start and stop from 0 to 1."""
    held = min(max(part, 0.0), 1.0)
    return held * held * (3 - 2 * held)


def through(frame: float, keys: list[tuple[float, float]]) -> float:
    """A value that passes softly through (frame, value) pairs."""
    for (start, first), (end, second) in zip(keys, keys[1:]):
        if frame <= end:
            return first + (second - first) * ease((frame - start) / (end - start))
    return keys[-1][1]


def make_material() -> bpy.types.Material:
    """One material for everything, with a small painted texture kept inside the file."""
    size = 64
    image = bpy.data.images.new("sample_palette", size, size)
    pixels = []
    for _row in range(size):
        for column in range(size):
            pixels += [*list(COLORS.values())[column * len(COLORS) // size], 1.0]
    image.pixels = pixels
    image.pack()
    material = bpy.data.materials.new("Sample paint")
    material.use_nodes = True
    texture = material.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    shader = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.7
    material.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    return material


def make_block(name: str, head: Vector, tail: Vector, wide: float, deep: float, color: str, material: bpy.types.Material):
    """A bevelled block from one point to another, painted with one colour of the palette."""
    along = tail - head
    bpy.ops.mesh.primitive_cube_add(size=1)
    block = bpy.context.object
    block.name = block.data.name = name
    across = Vector((1, 0, 0)) if abs(along.normalized().x) < 0.7 else Vector((0, 0, 1))
    third = along.normalized().cross(across).normalized()
    size = (wide, along.length * 0.96, deep)
    turn = Matrix((across, along.normalized(), third)).transposed()
    if turn.determinant() < 0:
        turn = Matrix((across, along.normalized(), -third)).transposed()
    for vertex in block.data.vertices:
        vertex.co = turn @ Vector(part * length for part, length in zip(vertex.co, size)) + (head + tail) / 2
    bevel = block.modifiers.new("Bevel", "BEVEL")
    bevel.width, bevel.segments = min(wide, deep) * 0.18, 2
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    place = (list(COLORS).index(color) + 0.5) / len(COLORS)
    for corner in block.data.uv_layers.active.data:
        corner.uv = (place + (corner.uv.x - 0.5) * 0.1, corner.uv.y)
    block.data.materials.append(material)
    return block


def color_of(bone: str) -> str:
    """The palette colour of a bone's block."""
    if bone in ("pelvis", "spine", "chest"):
        return "body"
    if bone in ("head", "neck"):
        return "head"
    return "ends" if bone.split(".")[0] in ("hand", "foot", "toe") else "limbs"


def make_figure(material: bpy.types.Material) -> bpy.types.Object:
    """The skeleton with a block on every bone but the root."""
    data = bpy.data.armatures.new("Sample")
    rig = bpy.data.objects.new("Sample", data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (parent, head, tail, _wide, _deep) in BONES.items():
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        bone.parent = data.edit_bones[parent] if parent else None
        bone.use_deform = name != "root"
    bpy.ops.object.mode_set(mode="OBJECT")
    for name, (_parent, head, tail, wide, deep) in BONES.items():
        if not wide:
            continue
        block = make_block(f"Block {name}", Vector(head), Vector(tail), wide, deep, color_of(name), material)
        block.vertex_groups.new(name=name).add(range(len(block.data.vertices)), 1.0, "REPLACE")
        block.parent = rig
        block.modifiers.new("Armature", "ARMATURE").object = rig
    return rig


def make_hammer(path: str, material: bpy.types.Material) -> None:
    """The prop: a hammer standing upright, held at its foot, in a file of its own."""
    handle = make_block("Hammer", Vector((0, 0, -0.06)), Vector((0, 0, 0.40)), 0.035, 0.035, "ends", material)
    head = make_block("Hammer head", Vector((0, -0.10, 0.40)), Vector((0, 0.10, 0.40)), 0.10, 0.10, "limbs", material)
    bpy.ops.object.select_all(action="DESELECT")
    handle.select_set(True)
    head.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_animations=False)
    for item in (handle, head):
        bpy.data.objects.remove(item)


def leg_turns(side: str, ankle_ahead: float, ankle_up: float, hip_down: float) -> Turns:
    """Bend a leg so that its ankle is so far ahead of the hip and so high, with the foot level."""
    hip, knee, ankle = (Vector(BONES[f"{name}.{side}"][1]) for name in ("thigh", "shin", "foot"))
    upper, lower = (knee - hip).length, (ankle - knee).length
    ahead, down = ankle_ahead, hip.z - hip_down - ankle_up
    reach = min((ahead * ahead + down * down) ** 0.5, (upper + lower) * 0.9999)
    lean = Vector((0, -1)).angle_signed(Vector((-ahead, -down)))
    inner = (upper * upper + reach * reach - lower * lower) / (2 * upper * reach)
    open_hip = Vector((inner, (1 - inner * inner) ** 0.5)).angle_signed(Vector((1, 0)))
    pointing = Vector((0.0, 0.0, -1.0))
    pointing.rotate(Quaternion((1, 0, 0), -lean - abs(open_hip)))
    if pointing.y > Vector((0, -ahead, -down)).normalized().y:
        pointing = Vector((0.0, 0.0, -1.0))
        pointing.rotate(Quaternion((1, 0, 0), lean - abs(open_hip)))
    middle = pointing * upper
    rest = Vector((0, -ahead, -down)).normalized() * reach - middle
    return {
        f"thigh.{side}": (knee - hip).rotation_difference(middle),
        f"shin.{side}": (ankle - knee).rotation_difference(rest),
        f"foot.{side}": Quaternion(),
        f"toe.{side}": Quaternion(),
    }


def standing(breath: float = 0.0) -> tuple[Turns, Vector]:
    """The pose every clip starts from: arms hanging, knees a little bent. Returns turns and the pelvis's move."""
    down = 0.025 + 0.004 * breath
    turns = {**leg_turns("L", 0.0, ANKLE, down), **leg_turns("R", 0.0, ANKLE, down)}
    turns["chest"] = about("x", -1.5 * breath)
    turns["head"] = turns["neck"] = Quaternion()
    for side, sign in (("L", 1), ("R", -1)):
        turns[f"upper_arm.{side}"] = about("y", 76 * sign)
        turns[f"forearm.{side}"] = turns[f"hand.{side}"] = about("x", -14) @ about("y", 80 * sign)
    return turns, Vector((0, 0, -down))


def idle(frame: int) -> tuple[Turns, Vector]:
    """Standing and breathing."""
    return standing((1 - cos(2 * pi * frame / 48)) / 2)


def walk(frame: int) -> tuple[Turns, Vector]:
    """Walking on the spot; the game moves the character forward by WALK_SPEED."""
    turns, _move = standing()
    down = 0.045 + 0.012 * cos(4 * pi * frame / WALK_FRAMES)
    for side, offset in (("L", 0.0), ("R", 0.5)):
        part = (frame / WALK_FRAMES + offset) % 1
        if part < 0.5:
            ahead, up = STEP * (1 - 4 * part), 0.0
        else:
            swing = (part - 0.5) * 2
            ahead, up = STEP * (2 * ease(swing) - 1), 0.09 * sin(pi * swing)
        turns.update(leg_turns(side, ahead, ANKLE + up, down))
        swing_arm = 24 * cos(2 * pi * part)
        sign = 1 if side == "L" else -1
        turns[f"upper_arm.{side}"] = about("x", swing_arm) @ about("y", 78 * sign)
        turns[f"forearm.{side}"] = turns[f"hand.{side}"] = about("x", swing_arm - 22) @ about("y", 80 * sign)
    return turns, Vector((0, 0, -down))


def strike(frame: int) -> tuple[Turns, Vector]:
    """A hammer blow with the right arm: a slow lift, a short hold, a fast blow and the way back."""
    turns, move = standing()
    lift = through(frame, [(0, 0), (13, -165), (16, -172), (21, -62), (25, -56), (36, 0)])
    lean = through(frame, [(0, 0), (13, 7), (16, 8), (21, -14), (25, -14), (36, 0)])
    twist = through(frame, [(0, 0), (13, -14), (16, -15), (21, 10), (25, 10), (36, 0)])
    body = about("z", twist) @ about("x", -lean)
    turns["spine"] = Quaternion().slerp(body, 0.5)
    turns["chest"] = body
    turns["neck"] = turns["head"] = Quaternion().slerp(body, 0.4)
    turns["upper_arm.R"] = body @ about("x", lift) @ about("y", -76)
    bend = through(frame, [(0, -14), (13, -52), (16, -52), (21, -10), (25, -10), (36, -14)])
    turns["forearm.R"] = turns["hand.R"] = body @ about("x", lift + bend) @ about("y", -80)
    for name, down in (("upper_arm.L", 76), ("forearm.L", 80), ("hand.L", 80)):
        turns[name] = body @ (about("x", 0 if name == "upper_arm.L" else -14) @ about("y", down))
    return turns, move


def wave(frame: int) -> tuple[Turns, Vector]:
    """The right hand waves, over whatever the legs do."""
    turns, move = standing()
    up = through(frame, [(0, 0), (12, 1), (30, 1), (42, 0)])
    side_to_side = 16 * sin(2 * pi * (frame - 12) / 9) * ease((frame - 10) / 4) * ease((32 - frame) / 4)
    turns["upper_arm.R"] = about("y", -76 + 70 * up)
    lowered = about("x", -14) @ about("y", -80)
    raised = about("y", 78 + side_to_side)
    turns["forearm.R"] = turns["hand.R"] = lowered.slerp(raised, up)
    turns["head"] = about("z", -8 * up)
    return turns, move


def write_clip(rig: bpy.types.Object, name: str, last: int, pose, bones: list[str]) -> None:
    """Key a clip on every frame, on the given bones only."""
    rest = {bone.name: bone.matrix_local.to_quaternion() for bone in rig.data.bones}
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    slot = action.slots.new("OBJECT", rig.name)
    bag = action.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    curves = {}
    for bone in bones:
        curves[bone] = [bag.fcurves.new(f'pose.bones["{bone}"].rotation_quaternion', index=i, group_name=bone) for i in range(4)]
    if "pelvis" in bones:
        curves["move"] = [bag.fcurves.new('pose.bones["pelvis"].location', index=i, group_name="pelvis") for i in range(3)]
    before: Turns = {}
    for frame in range(last + 1):
        turns, move = pose(frame)
        world: Turns = {}
        for bone, (parent, *_rest) in BONES.items():
            world[bone] = turns.get(bone, world[parent] if parent else Quaternion())
            if bone not in bones:
                continue
            above = world[parent] @ rest[parent] if parent else Quaternion()
            still = rest[parent].inverted() @ rest[bone] if parent else rest[bone]
            turn = still.inverted() @ above.inverted() @ world[bone] @ rest[bone]
            if bone in before and turn.dot(before[bone]) < 0:
                turn.negate()
            before[bone] = turn
            for curve, value in zip(curves[bone], turn):
                curve.keyframe_points.insert(frame, value, options={"FAST"}).interpolation = "LINEAR"
        for curve, value in zip(curves.get("move", []), rest["pelvis"].inverted() @ move):
            curve.keyframe_points.insert(frame, value, options={"FAST"}).interpolation = "LINEAR"
    for group in curves.values():
        for curve in group:
            curve.update()


def hammer_in_hand(rig: bpy.types.Object) -> list[list[float]]:
    """Where the hammer sits on the right hand, as the events file has it: it points forward when the arm hangs."""
    rest = rig.data.bones["hand.R"].matrix_local.to_quaternion().inverted()
    forward, along = rest @ Vector((0, -1, 0)), rest @ Vector((-1, 0, 0))
    third = forward.cross(along)
    matrix = Matrix((third, forward, along)).transposed()
    if matrix.determinant() < 0:
        matrix = Matrix((-third, forward, along)).transposed()
    held = along * 0.07
    return [[*(round(value, 6) for value in row), round(place, 6)] for row, place in zip(matrix, held)] + [[0.0, 0.0, 0.0, 1.0]]


def build(folder: str) -> dict:
    """Build everything and return what the events file needs."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = FPS
    material = make_material()
    make_hammer(f"{folder}/hammer.glb", material)
    rig = make_figure(material)
    write_clip(rig, "idle", 48, idle, list(BONES))
    write_clip(rig, "walk", WALK_FRAMES, walk, list(BONES))
    write_clip(rig, "strike", 36, strike, list(BONES))
    write_clip(rig, "upper_wave", 42, wave, UPPER)
    rig.animation_data_create().action = bpy.data.actions["idle"]
    rig.animation_data.action_slot = bpy.data.actions["idle"].slots[0]
    blocks = [f"Block {name}" for name, bone in BONES.items() if bone[3]]
    return {"legs": LEGS, "upper_body": UPPER, "blocks": blocks, "hammer": hammer_in_hand(rig), "walk_speed": WALK_SPEED}


RESULT = build(ARGS["folder"])  # noqa: F821  ARGS is given by the engine.
