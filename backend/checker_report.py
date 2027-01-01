"""The checker's report of a run, in the form the app keeps it."""
from typing import Any

from backend.common import now

# What the app's own checker adds to a fault and another copy may not: the worst frame, the bones, the value over the clip,
# the floor's height, and a sliding foot's way.
EXTRAS = ("frame", "parts", "series", "floor", "path")


def merge_faults(earlier: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """The checker's new results over the earlier ones of the same clips, in the app's form."""
    found = {name: read_faults(clip, False) for name, clip in report["clips"].items()}
    accepted = {name: read_faults(clip, True) for name, clip in report["clips"].items()}
    return {
        "ran": True,
        "checked": now(),
        "clips": {**earlier["clips"], **found},
        "accepted": {name: faults for name, faults in {**earlier["accepted"], **accepted}.items() if faults},
    }


def read_faults(clip: dict[str, Any], accepted: bool) -> list[dict[str, Any]]:
    """A clip's faults in the app's form: either those still open or those on the checker's allow list."""
    faults = []
    for fault in clip["faults"]:
        if ("allowed" in fault) != accepted:
            continue
        entry = {"check": fault["check"], "frames": fault["span"], "text": fault["text"]}
        for key in ("value", "limit", *EXTRAS):
            if fault.get(key) is not None:
                entry[key] = fault[key]
        if accepted:
            entry["reason"] = fault["allowed"]
        faults.append(entry)
    return faults
