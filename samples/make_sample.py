"""Make the sample character's files again: python samples/make_sample.py [folder]

Needs Blender. Without a folder the files are written beside this script. They are built in a folder that names nobody,
because Blender keeps the path a file was saved at inside it.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from backend.privacy import private_texts  # noqa: E402
from engine.client import Engine  # noqa: E402

FPS = 24
SIDES = ("L", "R")


def clip(kind: str, last: int, loop: bool, events: list, markers: list, **more: Any) -> dict[str, Any]:
    """One clip's entry in the events file."""
    return {
        "kind": kind, "loop": loop, "last_frame": last, "duration_seconds": last / FPS,
        "events": [{"frame": frame, "event": event, **extra} for frame, event, extra in events],
        "markers": [{"frame": frame, "label": label} for frame, label in markers],
        **more,
    }


def events_file(built: dict[str, Any]) -> dict[str, Any]:
    """What happens in each clip, and where the hammer sits."""
    held = {"initial_prop_both": "hammer"}
    return {
        "fps": FPS,
        "bone_sets": {"legs": built["legs"], "upper_body": built["upper_body"]},
        "attachments": {"hammer": {"hand.R": built["hammer"]}},
        "clips": {
            "idle": clip("full_body", 48, True, [], [(0, "Breathe in"), (24, "Breathe out")], **held),
            "walk": clip(
                "full_body", 24, True, [(0, "footfall", {"foot": "L"}), (12, "footfall", {"foot": "R"})],
                [(0, "Left foot down"), (12, "Right foot down")], **held,
            ),
            "strike": clip(
                "full_body", 36, False, [(18, "hit_window_start", {}), (22, "hit_window_end", {})],
                [(0, "Ready"), (13, "Hammer lifted"), (16, "Blow starts"), (22, "Blow ends"), (36, "Ready")],
                from_clip="idle", to_clip="idle", contact_damage={"parts": ["hand.R"]}, **held,
            ),
            "upper_wave": clip(
                "upper_body", 42, False,
                [(4, "prop_vanish", {"prop": "hammer", "hands": ["R"]}), (39, "prop_appear", {"prop": "hammer", "hands": ["R"]})],
                [(0, "Ready"), (12, "Hand up"), (30, "Hand goes down"), (42, "Ready")], **held,
            ),
        },
    }


def checker_config(built: dict[str, Any]) -> dict[str, Any]:
    """The sample's own limits, which show how such a file is written; the format is in tools/checker/README.md."""
    legs = [
        {"hip": f"thigh.{side}", "knee": f"shin.{side}", "ankle": f"foot.{side}", "toe": f"toe.{side}",
         "sole": [f"foot.{side}", f"toe.{side}"]} for side in SIDES
    ]
    joined = [[f"{name}.{side}", f"{above}.{side}"] for side in SIDES
              for name, above in (("forearm", "upper_arm"), ("shin", "thigh"), ("foot", "shin"), ("foot", "thigh"))]
    limbs = [f"{name}.{side}" for side in SIDES for name in ("upper_arm", "forearm", "thigh", "shin", "foot")]
    return {
        "_about": "The sample character. Only what is its own is written here; the rest is in tools/checker/defaults.py.",
        "fps": FPS,
        "legs": legs,
        "joint_limits": [
            {"bones": ["spine", "chest"], "from_rest_max_deg": 45},
            {"bones": ["neck", "head"], "from_rest_max_deg": 60},
            {"bones": [f"forearm.{side}" for side in SIDES], "from_rest_max_deg": 150},
            {"bones": [f"hand.{side}" for side in SIDES], "from_rest_max_deg": 80},
        ],
        "feet": {"travel_mps": {"walk": built["walk_speed"]}},
        "tell": {"limbs": {"arm": [f"upper_arm.{side}" for side in SIDES]}, "min_tell_s": {"unnamed": 0.5, "arm": 0.5}},
        "collision": {
            "body_meshes": built["blocks"],
            "parts": {"torso": ["pelvis"], "head": ["head"], **{name: [name] for name in limbs}},
            "movers": [name for name in limbs if name.split(".")[0] in ("forearm", "shin")],
            "ignore": [*joined, *([f"thigh.{side}", "torso"] for side in SIDES), *([f"upper_arm.{side}", "torso"] for side in SIDES)],
        },
    }


def physics_config() -> dict[str, Any]:
    """What the balance view is told about the sample; everything else it finds by itself."""
    return {
        "_about": "The sample character. The hammer is as dense as the body; feet and hands are found from the checker config.",
        "prop_density": 1.0,
        "thresholds": {"off_balance_m": 0.10},
    }


def make(folder: Path) -> list[str]:
    """Build the files in a folder and return their names."""
    folder.mkdir(parents=True, exist_ok=True)
    neutral = Path(os.environ.get("PUBLIC") or tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="model_forge_sample_", dir=neutral) as name:
        made = Path(name)
        with Engine() as engine:
            built = engine.call("run_script", path=str(HERE / "build_in_blender.py"), args={"folder": made.as_posix()})
            cleaner = HERE.parent / "backend" / "blender" / "clean_names.py"
            engine.call("run_script", path=str(cleaner), args={"names": private_texts()})
            engine.call("export_glb", path=str(made / "sample.glb"))
            engine.call("save", blend=str(made / "sample.blend"))
        for file, content in (
            ("sample_events.json", events_file(built)),
            ("sample_checker.json", checker_config(built)),
            ("sample_physics.json", physics_config()),
        ):
            (made / file).write_text(json.dumps(content, indent=1), encoding="utf-8")
        names = sorted(path.name for path in made.iterdir())
        for file in names:
            shutil.copyfile(made / file, folder / file)
    return names


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE
    print(f"Wrote to {target}: {', '.join(make(target))}")
