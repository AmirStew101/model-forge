"""The checker config of a model that has none: what its bones and clips say by themselves, and nothing more."""
from pathlib import Path
from typing import Any

from backend.clips import describe_clips, split_name
from backend.glb import Glb
from backend.limbs import limbs_of

ABOUT = (
    "Worked out by the app: it names only the legs, found by their bone names; the frame rate and what is let pass come"
    " from the clips and the rest pose, and everything else is the checker's general values."
)
# Words in a looping clip's name that say the character moves over the ground. A game moves the character itself while
# such a clip plays, so its feet have to slide back in it.
GROUND_WORDS = frozenset({
    "walk", "walking", "run", "running", "jog", "jogging", "sprint", "sprinting", "strafe", "strafing", "crawl", "crawling",
})
# Words that say only that a clip repeats. Such a clip may well move over the ground under another name, as a
# charge does.
REPEAT_WORDS = frozenset({"loop", "looping", "cycle"})
# Words that say the character stays where it is, so that its feet must not slide however the clip repeats.
STAY_WORDS = frozenset({
    "idle", "idling", "stand", "standing", "hold", "holding", "breathe", "breathing", "breath",
})
# Metres off the floor that no clip reaches. A GLB does not say which clips leap, so without the character's own config
# a body off the floor is never a fault. The checker takes no null here; what is under the floor is still one.
ANY_HEIGHT = 1000
# Limits that no knee passes, for a rest pose that does not show which way the knees hinge. Null is measured and not
# checked; the other takes no null, and half a turn is the most there is.
ANY_KNEE = {"bend": [None, None], "off_foot_max_deg": 180}


def worked_out_config(glb: Path, events: dict[str, Any]) -> dict[str, Any]:
    """A config for the app's own checker, from a GLB and its events. What it leaves out, the checker fills in by itself.

    The arms are left out: the general limits fit only an arm whose rest pose is as the checker expects it.
    """
    with Glb(glb) as opened:
        described = describe_clips(opened, events)
    on_the_spot = [clip["name"] for clip in described["clips"] if clip["loop"] and is_named_as_moving(clip["name"])]
    limbs = limbs_of(glb)
    config = {
        "_about": ABOUT,
        "fps": described["fps"],
        "legs": limbs["legs"],
        "feet": {"sliding_clips": on_the_spot, "float_max_m": ANY_HEIGHT},
    }
    if limbs["legs"] and not limbs["counts"]["knees_checked"]:
        config["knee"] = ANY_KNEE
    return config


def is_named_as_moving(name: str) -> bool:
    """Whether a looping clip's name says that it moves over the ground, or only that it repeats and not that it stays."""
    words = set(split_name(name))
    return bool(words & GROUND_WORDS or (words & REPEAT_WORDS and not words & STAY_WORDS))
