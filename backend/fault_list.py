"""The faults of a version as the page shows them: with their parts and numbers read, and those the user ignores apart."""
import hashlib
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.common import ForgeError, now, read_json, write_json
from backend.fault_text import allowed_range, frame_in, read_fault
from backend.fault_ways import Ways
from backend.glb import Glb
from backend.library import Library

Fault = dict[str, Any]
# Whether a fault is the same as before is asked of its bones only here: of the skin under the floor, the checker makes
# one fault for a clip, and a foot that was let pass must not let a hand pass.
BY_LOWEST_BONE = ("floor", "skin")
# Two events of one name are told apart by their frames alone.
BY_FRAME = (("events", "outside"), ("events", "shows"))
# How the titles of a version's legs and feet end.
LEGS = ("leg", "foot")


def bone_names(glb: Path) -> list[str]:
    """The names of a GLB's bones."""
    with Glb(glb) as opened:
        nodes = opened.doc["nodes"]
        joints = {joint for skin in opened.doc.get("skins", []) for joint in skin["joints"]}
    return [nodes[joint].get("name", str(joint)) for joint in sorted(joints)]


def describe_faults(faults: list[Fault], bones: list[str], group: str = "clips") -> list[Fault]:
    """A clip's stored faults with what their sentences say: `parts`, `what`, `unit`, `range`, the worst `frame`, and an `id`.

    The id is the same for the same fault in another check, whatever its numbers and frames are then; only that of an event
    goes with the event's frame. Those of another `group` than the open faults have ids of their own.
    """
    described, seen = [], {}
    for fault in faults:
        words = read_fault(fault["check"], fault["text"], bones)
        # What the app's own checker says outright counts before what its sentence says.
        parts = [name for name in fault.get("parts", []) if name in bones] or words.parts
        entry = {**fault, "what": words.what, "unit": words.unit, "subject": words.subject, "parts": parts}
        if words.value is not None:
            entry["value"], entry["limit"] = words.value, words.limit
        entry["range"] = allowed_range(fault["check"], words.what, entry.get("limit"))
        entry["frame"] = worst_frame(entry)
        key = [fault["check"], words.what, words.subject]
        if (fault["check"], words.what) == BY_LOWEST_BONE:
            key += parts[:1]
        if (fault["check"], words.what) in BY_FRAME:
            key.append(str(entry["frame"]))
        text = "|".join(key)
        seen[text] = seen.get(text, 0) + 1
        entry["id"] = hashlib.sha1(f"{text}|{seen[text]}".encode()).hexdigest()[:12] + ("" if group == "clips" else group[0])
        described.append(entry)
    return described


def worst_frame(fault: Fault) -> float | None:
    """The frame a fault is worst at. A foot that slides is the farthest from where it came down at the end of its way."""
    if fault["check"] == "slide":
        series = fault.get("series")
        if series:
            return series["frames"][series["values"].index(max(series["values"]))]
        return fault["frames"][1] if fault["frames"] else None
    if fault.get("frame") is not None:
        return fault["frame"]
    found = frame_in(fault["text"])
    return found if found is not None else fault["frames"][0] if fault["frames"] else None


def is_same(kept: Fault, fault: Fault) -> bool:
    """Whether a fault is one that was ignored: the same thing measured on the same bones, whatever the numbers and frames."""
    if any(kept[key] != fault[key] for key in ("check", "what", "subject")):
        return False
    if (fault["check"], fault["what"]) in BY_FRAME:
        return kept.get("frame") == fault.get("frame")
    if (fault["check"], fault["what"]) == BY_LOWEST_BONE:
        return fault["parts"][:1] == [] or fault["parts"][0] in kept["parts"]
    return True


def match_ignored(kept: list[Fault], faults: list[Fault]) -> dict[int, Fault]:
    """Which ignored entry each fault belongs to, by the fault's place. An entry takes one fault, the nearest in time."""
    def distance(entry: Fault, place: int) -> float:
        """How many frames lie between where a fault was and where it is."""
        before, after = (fault["frames"][0] if fault["frames"] else fault.get("frame") for fault in (entry, faults[place]))
        return abs(before - after) if before is not None and after is not None else 0.0

    taken: dict[int, Fault] = {}
    for entry in kept:
        places = [place for place, fault in enumerate(faults) if place not in taken and is_same(entry, fault)]
        if places:
            taken[min(places, key=lambda place: distance(entry, place))] = entry
    return taken


class FaultList:
    """Gives a version's faults, and keeps which of them the user ignores, for the model as a whole."""

    def __init__(self, library: Library, results: Callable[[str, int], dict[str, Any]]) -> None:
        """Keep the library and what reads the stored results of a version."""
        self._library = library
        self._results = results
        self._lock = threading.Lock()
        # What was last described of a version, beside the results it was made from.
        self._described: dict[Path, tuple[dict[str, Any], dict[str, Any]]] = {}

    def _file(self, model_id: str) -> Path:
        """Where a model's ignored faults are kept."""
        return self._library.folder(model_id) / "ignored_faults.json"

    def _read(self, model_id: str, number: int) -> dict[str, Any]:
        """A version's results with every fault described."""
        folder = self._library.version_folder(model_id, number)
        results = self._results(model_id, number)
        known = self._described.get(folder)
        if known is None or known[0] is not results:
            glb, described = folder / "model.glb", dict(results)
            bones = bone_names(glb) if results["clips"] else []
            for group in ("clips", "accepted"):
                described[group] = {clip: describe_faults(faults, bones, group) for clip, faults in results[group].items()}
            if any(described["clips"].values()):
                info = self._library.info(model_id, number)
                with Glb(glb) as opened:
                    ways = Ways(opened, self._legs(model_id, info["parts"]), info["fps"])
                    for clip, faults in described["clips"].items():
                        for fault in faults:
                            fault["fix"] = ways.find(clip, fault)
            known = self._described[folder] = (results, described)
        return known[1]

    def _legs(self, model_id: str, limbs: list[dict[str, Any]]) -> set[str]:
        """The bones of the legs and feet: those found by their names, and those the model's checker config names."""
        legs = {name for limb in limbs if limb["title"].lower().endswith(LEGS) for name in limb["bones"]}
        config = self._library.record(model_id)["source"]["checker_config"]
        try:
            listed = read_json(Path(config), {}).get("legs", []) if config else []
            return legs.union(*([leg[key] for key in ("hip", "knee", "ankle", "toe")] for leg in listed))
        except (OSError, ValueError, LookupError, TypeError, AttributeError):
            # A config that cannot be read is the checker's to complain about.
            return legs

    def shown(self, model_id: str, number: int) -> dict[str, Any]:
        """What the checks of a version have found: open faults as `clips`, and apart from them `ignored` and `accepted`."""
        described = self._read(model_id, number)
        kept = read_json(self._file(model_id), [])
        clips, ignored = {}, {}
        for clip, faults in described["clips"].items():
            taken = match_ignored([entry for entry in kept if entry["clip"] == clip], faults)
            clips[clip] = [fault for place, fault in enumerate(faults) if place not in taken]
            if taken:
                ignored[clip] = [faults[place] for place in sorted(taken)]
        return {**described, "clips": clips, "ignored": ignored}

    def find(self, model_id: str, number: int, clip: str, fault_id: str, group: str = "clips") -> Fault:
        """A fault of a version by its id, among the open ones or in another group."""
        for fault in self.shown(model_id, number)[group].get(clip, []):
            if fault["id"] == fault_id:
                return fault
        raise ForgeError("This fault is not in the list any more.", 404)

    def ignore(self, model_id: str, number: int, clip: str, fault_id: str) -> dict[str, Any]:
        """Ignore a fault of the model and return the version's faults."""
        with self._lock:
            fault = self.find(model_id, number, clip, fault_id)
            record = self._library.record(model_id)
            entry = {key: fault[key] for key in ("check", "what", "subject", "parts", "frames", "frame", "text")}
            # A result may still be rejected, and its number then goes to another.
            entry |= {"clip": clip, "version": min(number, record["current"]) if number == record.get("pending") else number}
            kept = read_json(self._file(model_id), [])
            write_json(self._file(model_id), [*kept, {**entry, "ignored": now()}])
        return self.shown(model_id, number)

    def unignore(self, model_id: str, number: int, clip: str, fault_id: str) -> dict[str, Any]:
        """List an ignored fault again and return the version's faults."""
        with self._lock:
            kept = read_json(self._file(model_id), [])
            faults = self._read(model_id, number)["clips"].get(clip, [])
            taken = match_ignored([entry for entry in kept if entry["clip"] == clip], faults)
            entry = next((taken[place] for place in taken if faults[place]["id"] == fault_id), None)
            if entry is None:
                raise ForgeError("This fault is not ignored any more.", 404)
            write_json(self._file(model_id), [other for other in kept if other is not entry])
        return self.shown(model_id, number)

    def settle(self, model_id: str, number: int, clips: list[str]) -> None:
        """After a check of these clips, forget the ignored faults that it no longer finds.

        Only the current version counts: an older one, or a result that may be rejected, says nothing about what is kept.
        Nor does a version older than the one the fault was last seen in.
        """
        with self._lock:
            kept = read_json(self._file(model_id), [])
            if not kept or self._library.record(model_id)["current"] != number:
                return
            found = self._read(model_id, number)["clips"]
            left = []
            for clip in {entry["clip"]: None for entry in kept}:
                entries = [entry for entry in kept if entry["clip"] == clip]
                if clip not in clips or clip not in found:
                    left += entries
                    continue
                taken = match_ignored(entries, found[clip])
                for entry in entries:
                    place = next((place for place, owner in taken.items() if owner is entry), None)
                    if place is not None:
                        fault = found[clip][place]
                        seen = {key: fault[key] for key in ("frames", "frame", "text")}
                        left.append({**entry, **seen, "version": max(number, entry["version"])})
                    elif number < entry["version"]:
                        left.append(entry)
            write_json(self._file(model_id), left)
