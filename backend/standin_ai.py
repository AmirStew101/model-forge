"""Stands in for the AI, in the self-test and in tests: set ai_provider to custom, and ai.custom.command to

    "<python>" "<this file>" {brief}

It bends one bone in the note's clip and, against the brief, shifts another clip, so that the lock has work to do.
A brief whose note says "do nothing" gets no change, one that says "wait" is held for a minute first, and one that says
"retime to 36" also has its clip stretched or squeezed to end at that frame, with its events entry moved to match. After
the number, "silently" leaves no entry and "badly" leaves one with a frame past the clip's end.

For a note on the model it widens one mesh and shifts a clip; "rename a bone" also renames the first bone a clip moves.
"""
import json
import re
import sys
import time
from pathlib import Path


def turned(quaternion: list[float]) -> list[float]:
    """The same pose turned by about 23 degrees more around the bone's own X."""
    w, x, y, z = quaternion
    c, s = 0.98, 0.199
    return [w * c - x * s, w * s + x * c, y * c + z * s, z * c - y * s]


def write_entry(job: Path, old_last: float, new_last: int, badly: bool) -> None:
    """Leave the clip's events entry with every frame moved in proportion, or with one frame past the end."""
    given = job / "before_events_clip.json"
    if not given.is_file():
        return
    entry = json.loads(given.read_text(encoding="utf-8"))
    for beat in entry.get("events", []) + entry.get("markers", []):
        beat["frame"] = round(beat["frame"] * new_last / old_last)
    entry["duration_seconds"] *= new_last / entry["last_frame"]
    entry["last_frame"] = new_last
    if badly:
        entry["events"][0]["frame"] = new_last + 50
    (job / "out" / "events_clip.json").write_text(json.dumps(entry), encoding="utf-8")


# Run inside Blender: widen the first mesh and, when wanted, rename a bone that a clip moves.
MODEL_SCRIPT = """
import bpy
from engine.actions import action_curves, curve_bone
mesh = next(item for item in bpy.data.objects if item.type == "MESH" and (item.vertex_groups or not bpy.data.armatures))
blocks = mesh.data.shape_keys.key_blocks if mesh.data.shape_keys else []
for points in [mesh.data.vertices, *(block.data for block in blocks)]:
    for point in points:
        point.co.x *= 1.1
RESULT = {"mesh": mesh.name, "bone": None}
if ARGS["rename"]:
    bone = next(name for action in bpy.data.actions for name in map(curve_bone, action_curves(action)) if name)
    rig = next(item for item in bpy.data.objects if item.type == "ARMATURE")
    rig.data.bones[bone].name = bone + "_new"
    RESULT["bone"] = bone
"""


def edit_model(job: Path, brief: str, blender: str) -> str:
    """Do a note on the model and return the report."""
    from engine.client import Engine

    script = job / "widen.py"
    script.write_text(MODEL_SCRIPT, encoding="utf-8")
    with Engine(blend=job / "work.blend", blender=blender) as engine:
        done = engine.call("run_script", path=str(script.absolute()), args={"rename": "> rename a bone" in brief})
        actions = [row["name"] for row in engine.call("actions")]
        if actions:
            engine.call("shift", action=actions[0], frames=2)
        engine.call("save", blend=str((job / "out" / "model.blend").absolute()))
    return f"Stand-in: widened {done['mesh']}, renamed {done['bone']}, and shifted {actions[0] if actions else 'no clip'}.\n"


def main() -> None:
    """Read the brief, edit the working file and leave the files it asks for."""
    sys.path.insert(0, ".")
    from engine.client import Engine

    brief = Path(sys.argv[1]).read_text(encoding="utf-8")
    job = Path(re.search(r"job's own folder is `([^`]+)`", brief).group(1))
    blender = re.search(r"- Blender: `([^`]+)`", brief).group(1)
    if "> wait" in brief:
        time.sleep(60)
    if brief.startswith("# A note on a model"):
        (job / "out" / "REPORT.md").write_text(edit_model(job, brief, blender), encoding="utf-8")
        print("Done.")
        return
    clip = re.search(r"Written on the clip `([^`]+)`", brief).group(1)
    with Engine(blend=job / "work.blend", blender=blender) as engine:
        actions = {row["name"]: row for row in engine.call("actions")}
        bone, frame = actions[clip]["bones"][0], round(actions[clip]["last"] / 2)
        pose = engine.call("pose_sample", action=clip, frames=[frame], bones=[bone])
        now = pose["samples"][0]["bones"][bone]["pose"]["quaternion"]
        if "> do nothing" not in brief:
            engine.call("set_key", action=clip, bone=bone, frame=frame, rotation_quaternion=turned(now))
        retime = re.search(r"^> retime to (\d+) ?(silently|badly)?", brief, re.MULTILINE)
        if retime:
            engine.call("retime", action=clip, anchors=[[0, 0], [actions[clip]["last"], int(retime.group(1))]])
            if retime.group(2) != "silently":
                write_entry(job, actions[clip]["last"], int(retime.group(1)), retime.group(2) == "badly")
        other = next((name for name in actions if name != clip), None)
        if other is not None:
            engine.call("shift", action=other, frames=2)
        engine.call("save", blend=str((job / "out" / "model.blend").absolute()))
        engine.call("export_glb", path=str((job / "out" / "model.glb").absolute()), actions=[clip])
    (job / "out" / "REPORT.md").write_text(f"Stand-in: bent {bone} at frame {frame} of {clip}, and shifted {other}.\n", encoding="utf-8")
    print("Done.")


if __name__ == "__main__":
    main()
