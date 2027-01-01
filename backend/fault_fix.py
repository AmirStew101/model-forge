"""Work out a change that removes a fault for certain, with the edits the app can make by hand, and try it out.

A way is offered only for the kinds of fault that it can remove without judging the motion by eye. What is offered is then
worked out in a job: the change is written into a copy of the GLB, the checker measures that copy, and only a change after
which the fault is gone and nothing else is new or worse, on any clip of the model, is given to the user. Blender has no part
in it: the edit itself is made afterwards, as any other.
"""
import math
import re
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np

from backend.checker_report import read_faults
from backend.clip_edit import ClipEdit, Parts
from backend.clip_events import whole
from backend.common import WORKSPACE, ForgeError, read_json
from backend.fault_list import bone_names, describe_faults
from backend.fault_text import NUMBER, listed_frames, read_amounts, read_seam
from backend.fault_ways import angle, bad_key, stretch_of, turn_between
from backend.glb import Glb
from backend.glb_splice import REST, Pose, own_pose
from backend.jobs import JobRunner

Fault = dict[str, Any]
Request = dict[str, Any]

# More than this is another pose, which somebody has to look at and make.
MOST_TURN = 30.0
MOST_MOVE = 0.1
# How far inside its limit a joint is brought, in the measure's own unit.
INSIDE = {"°": 0.5, "": 0.02, "mm": 0.1}
# How fast a change comes in and goes away, in degrees a frame, and over how many frames.
BLEND_SPEED = 1.5
LEAST_BLEND, MOST_BLEND = 3, 24
# How often a turn is corrected by what was measured of it.
MOST_TRIES = 5
# The smallest turn of a try that finds out which way a measure goes, and the largest.
LEAST_PROBE, MOST_PROBE = 0.2, 2.0
# Two poses this near need no change, in degrees and in the bone's own units.
SAME_TURN, SAME_MOVE = 0.02, 1e-6
# How much worse another fault may measure and still count as unchanged.
ROUNDING = 0.02
AT_FRAME = re.compile(rf" at f({NUMBER}) is outside")
# The frames of these are the time before the blow itself, and the more of them there are, the better.
WARNINGS = ("tell", "striking", "warns")


class NoFix(Exception):
    """Why there is no change that is sure to help, in one sentence."""


# Poses -------------------------------------------------------------------------------------------

def turn_about(axis: np.ndarray, degrees: float) -> np.ndarray:
    """A turn of so many degrees about an axis."""
    half = math.radians(degrees) / 2
    return np.append(axis / np.linalg.norm(axis) * math.sin(half), math.cos(half))


def rest_pose(glb: Path, bone: str) -> tuple[np.ndarray, np.ndarray]:
    """A bone's turn and place at rest."""
    with Glb(glb) as opened:
        node = next(node for node in opened.doc["nodes"] if node.get("name") == bone)
    return np.array(node.get("rotation", REST["rotation"]), dtype=float), np.array(node.get("translation", REST["translation"]), dtype=float)


# The job -----------------------------------------------------------------------------------------

class FaultFixes:
    """Queues the working out of a fix. The fix itself is then sent as an edit by hand."""

    def __init__(self, parts: Parts, make_edit: Callable[..., ClipEdit]) -> None:
        """Keep the parts an edit needs, and what makes an edit from a request."""
        self._parts = parts
        self._make_edit = make_edit

    def start(self, model_id: str, number: int, clip: str, fault_id: str) -> str:
        """Queue it and return the job's id."""
        record = self._parts.library.record(model_id)
        if number != record["current"]:
            raise ForgeError(f"Only the current version, {record['current']}, can be edited.")
        fault = self._parts.checker.faults.find(model_id, number, clip, fault_id)
        if not fault.get("fix"):
            raise ForgeError("The app has no way to remove this fault that is sure to be right.")

        def work(jobs: JobRunner, job_id: str) -> dict[str, Any]:
            """Find a change and try it out. Finding none is an answer too."""
            with tempfile.TemporaryDirectory(prefix=".edit-", dir=WORKSPACE, ignore_cleanup_errors=True) as name:
                search = Search(self._parts, self._make_edit, job_id, model_id, number, clip, fault, Path(name))
                try:
                    return {"clip": clip, "fault": fault_id, **search.find()}
                except NoFix as reason:
                    return {"clip": clip, "fault": fault_id, "edit": None, "reason": str(reason)}

        return self._parts.jobs.add("fix", model_id, f"Work out a fix on {clip} of {record['name']}", work, step=None, clip=clip)


class Search:
    """One search for a change that removes a fault and makes no other."""

    def __init__(
        self, parts: Parts, make_edit: Callable[..., ClipEdit], job_id: str, model_id: str, number: int, clip: str, fault: Fault,
        folder: Path,
    ) -> None:
        """Look at the version the fix was asked for, which has to be the current one still."""
        self._parts, self._make_edit, self._job_id = parts, make_edit, job_id
        self._model_id, self._clip, self._fault, self._folder = model_id, clip, fault, folder
        library = parts.library
        self._number = number
        self._refuse_unless_current(library.record(model_id)["current"])
        version = library.version_folder(model_id, self._number)
        self._glb, self._events = version / "model.glb", version / "events.json"
        self._fps = library.info(model_id, self._number)["fps"]
        with Glb(self._glb) as opened:
            self._last = next(item.duration for item in opened.animations if item.name == clip) * self._fps
        self._tries = 0
        # What the last try's edit remarked, and the faults there were: of this clip, and of every clip once that is needed.
        self._remarks: list[str] = []
        self._before: dict[str, list[Fault]] = {}
        self._knows_every_clip = False

    def _refuse_unless_current(self, current: int) -> None:
        """Refuse when another version has become the current one, because an edit is always made on that one."""
        if current != self._number:
            raise ForgeError(
                f"This fix was asked for on version {self._number}, and the current version is now {current}. Ask for it again there."
            )

    def find(self) -> dict[str, Any]:
        """The change, in words and as the request for the edit that makes it."""
        self._parts.jobs.step("Measuring it as it is")
        self._before = self._measure(self._glb, self._events, [self._clip])
        now = self._target(self._before)
        if now is None:
            raise NoFix("This fault is not there any more. Run the checks on this clip again.")
        self._fault = {**self._fault, **now}
        ways: dict[str, Callable[[], tuple[Request, list[str]]]] = {
            "turn": self._turn, "move": self._move, "close": self._close, "key": self._mend_key, "retime": self._stretch,
            "events": self._move_event,
        }
        request, lines = ways[self._fault["fix"]]()
        checked = (
            "Tried out: the checks no longer find this fault. Every clip of the model was compared with how it was before, and"
            " nothing is new or worse."
        )
        return {"edit": request, "lines": lines, "checked": checked, "before": self._fault["text"], "reason": None}

    # Trying out ----------------------------------------------------------------------------------

    def _measure(self, glb: Path, events: Path, clips: list[str] | None) -> dict[str, list[Fault]]:
        """The open faults the checker finds on some clips of a file, or on all of them, described."""
        report = self._parts.checker.measure(self._job_id, self._model_id, glb, events, clips)
        bones = bone_names(glb)
        return {name: describe_faults(read_faults(clip, False), bones) for name, clip in report["clips"].items()}

    def _target(self, found: dict[str, list[Fault]]) -> Fault | None:
        """The fault that is to go, as it is in some results, or None when it is gone."""
        return next((fault for fault in found[self._clip] if fault["id"] == self._fault["id"]), None)

    def _try(self, request: Request) -> dict[str, list[Fault]]:
        """Make an edit on a copy of the GLB and measure this clip of it."""
        self._tries += 1
        self._parts.jobs.step(f"Trying a change, {self._tries}")
        try:
            edit = self._make_edit(self._parts, self._model_id, self._clip, request["kind"], request)
            self._remarks = edit.deliver(self._folder)
        except ForgeError as error:
            raise NoFix(error.message) from error
        self._refuse_unless_current(edit.number)
        return self._measure(self._folder / "model.glb", self._folder / "events.json", [self._clip])

    def _harm(self, after: dict[str, list[Fault]]) -> str | None:
        """The first fault that a change has made, or made worse, as a sentence; None when it has done neither."""
        for clip, faults in after.items():
            before = as_before(self._before.get(clip, []), faults)
            for fault in faults:
                was = before.get(fault["id"])
                where = "" if clip == self._clip else f" on {clip}"
                if was is None:
                    return f"it would make another fault{where}: {fault['text']}"
                if is_worse(was, fault):
                    return f"it would make another fault worse{where}: {fault['text']}"
        return None

    def _wrong_elsewhere(self) -> str | None:
        """What the last try's edit remarks, which always is that something else no longer fits or has to be looked at."""
        return next(iter(self._remarks), None)

    def _problem(self, after: dict[str, list[Fault]]) -> str | None:
        """What is wrong with the last try, after which the fault is gone; None when nothing is, on any clip of the model."""
        problem = self._wrong_elsewhere() or self._harm(after)
        if problem is not None:
            return problem
        if not self._knows_every_clip:
            self._parts.jobs.step("Measuring every clip as it is")
            self._before = self._measure(self._glb, self._events, None)
            self._knows_every_clip = True
        self._parts.jobs.step("Measuring every clip with this change")
        return self._harm(self._measure(self._folder / "model.glb", self._folder / "events.json", None))

    def _settle(self, request: Request) -> str | None:
        """Try a change. Returns None when it is right, or else what is wrong with it."""
        after = self._try(request)
        if self._target(after) is not None:
            return f"the fault would still be there: {self._target(after)['text']}"
        return self._problem(after)

    def _first_right(self, requests: Iterator[Request]) -> Request:
        """The first of these changes that is right; the reason is that of the last one when none is."""
        problem = "nothing could be tried."
        for request in requests:
            problem = self._settle(request)
            if problem is None:
                return request
        raise NoFix(f"No change was found that only removes this fault: {problem}")

    # Turning a joint back inside its limit -------------------------------------------------------

    def _turn(self) -> tuple[Request, list[str]]:
        """Turn the joint back by as much as brings its worst frame inside, on the frames where it is outside."""
        fault = self._fault
        bone = fault["parts"][0]
        step = self._needed()
        problem: str | None = None
        for span in self._spans(abs(step) if fault["unit"] == "°" else MOST_TURN / 2):
            axis, rate = self._own_axis(bone) if fault["what"] == "turn" else self._find_axis(bone, span)
            degrees = step / rate
            for _try in range(MOST_TRIES):
                if abs(degrees) > MOST_TURN:
                    raise NoFix(
                        f"{bone} would have to turn by {abs(degrees):.0f}°. More than {MOST_TURN:g}° is another pose, which has to"
                        " be made by eye. Turn on Pose to make it."
                    )
                request = pose_request([{"bone": bone, "rotation": turn_about(axis, degrees).tolist()}], span)
                after = self._try(request)
                found = self._target(after)
                if found is None:
                    problem = self._problem(after)
                    if problem is None:
                        return request, self._pose_lines(request)
                    break
                # What is still missing is asked of the joint at the rate it has answered so far.
                degrees += (self._wanted(found["value"]) - found["value"]) / rate
            else:
                problem = "the joint moves too much here for one turn to bring every frame inside."
        raise NoFix(f"No turn was found that only removes this fault: {problem}")

    def _needed(self) -> float:
        """How much the measure has to change, in its own unit, with a minus for down."""
        fault = self._fault
        low, high = fault["range"]
        series = fault.get("series")
        if low is not None and high is not None and series:
            inside = [value for frame, value in zip(series["frames"], series["values"])
                      if fault["frames"][0] - 0.5 <= frame <= fault["frames"][1] + 0.5]
            if max(inside) - min(inside) > high - low - 2 * INSIDE[fault["unit"]]:
                # There is no room to spare, so the whole stretch is laid evenly about the middle of the range.
                return (low + high) / 2 - (max(inside) + min(inside)) / 2
        return self._wanted(fault["value"]) - fault["value"]

    def _wanted(self, value: float) -> float:
        """The value that a measure past its limit is to have: the limit, and a little inside it."""
        low, high = self._fault["range"]
        room = INSIDE[self._fault["unit"]]
        if low is not None and high is not None:
            room = min(room, (high - low) / 2)
        return low + room if low is not None and value < low else high - room

    def _spans(self, degrees: float) -> Iterator[dict[str, Any]]:
        """The frames a change can be on: those of the fault, fading out beside them, or else the whole clip."""
        first, last = math.floor(self._fault["frames"][0]), math.ceil(self._fault["frames"][1])
        blend = min(MOST_BLEND, max(LEAST_BLEND, math.ceil(degrees / BLEND_SPEED)))
        if first > 0 or last < math.floor(self._last):
            yield {"mode": "range", "start": first, "end": min(last, math.ceil(self._last)), "blend": blend}
        yield {"mode": "clip", "blend": 0}

    def _own_axis(self, bone: str) -> tuple[np.ndarray, float]:
        """The axis about which a joint is turned from rest where it is worst; turning about it changes just that."""
        turned = own_pose(self._glb, self._clip, self._fault["frame"], self._fps)[bone][0]
        return turn_between(rest_pose(self._glb, bone)[0], turned)[:3], 1.0

    def _find_axis(self, bone: str, span: dict[str, Any]) -> tuple[np.ndarray, float]:
        """The axis that changes a measure most, and how much a degree about it does, found by three small turns."""
        value = self._fault["value"]
        probe = min(MOST_PROBE, max(LEAST_PROBE, overrun(self._fault) / 2)) if self._fault["unit"] == "°" else MOST_PROBE
        rates = []
        for axis in np.eye(3):
            answers = []
            for degrees in (probe, -probe):
                request = pose_request([{"bone": bone, "rotation": turn_about(axis, degrees).tolist()}], span)
                found = self._target(self._try(request))
                if found is not None:
                    answers.append((found["value"] - value) / degrees)
                    break
            # Where neither way leaves a fault to read, both bring it inside, and the axis says nothing.
            rates.append(answers[0] if answers else 0.0)
        rate = float(np.linalg.norm(rates))
        if rate < 1e-4:
            raise NoFix(f"Turning {bone} does not change what is measured here.")
        return np.array(rates) / rate, rate

    # The other ways ------------------------------------------------------------------------------

    def _move(self) -> tuple[Request, list[str]]:
        """Push a bone that has left its joint back onto it."""
        bone = self._fault["parts"][0]
        away = own_pose(self._glb, self._clip, self._fault["frame"], self._fps)[bone][1]
        back = (rest_pose(self._glb, bone)[1] - away).tolist()
        request = self._first_right(pose_request([{"bone": bone, "translation": back}], span) for span in self._spans(0))
        return request, self._pose_lines(request)

    def _close(self) -> tuple[Request, list[str]]:
        """Bring the last pose of a loop onto its first one, or a clip's end onto the pose of the clip it joins."""
        seam = read_seam(self._fault["text"])
        entry = read_json(self._events, {}).get("clips", {}).get(self._clip, {})
        if entry.get("companion"):
            raise NoFix("Another clip plays the rest of the body here, and the app cannot tell which of the two is to change.")
        is_loop = self._fault["check"] == "loop"
        if not is_loop and any(fault["check"] == "loop" for fault in self._measure(self._glb, self._events, [seam.other])[seam.other]):
            raise NoFix(f"{seam.other} does not end on its own first pose. Fix that loop first: this fault may go with it.")
        poses = [own_pose(self._glb, self._clip, seam.frame, self._fps), own_pose(self._glb, seam.other, seam.other_frame, self._fps)]
        # Both ends of a loop are its own. The last one goes first, because what leads into the clip stays as it is.
        ends = [(seam.other_frame, poses[1], poses[0]), (seam.frame, *poses)] if is_loop else [(seam.frame, *poses)]
        requests = (self._reach(frame, pose, wanted) for frame, pose, wanted in ends)
        request = self._first_right(requests)
        at = request["span"]["start"]
        where = "last" if at > 0 else "first"
        other = "the first one" if is_loop and at > 0 else "the last one" if is_loop else f"{seam.other} at frame {seam.other_frame:g}"
        return request, [f"The {where} pose of {self._clip} becomes that of {other}:", *self._pose_lines(request)]

    def _reach(self, frame: float, pose: Pose, wanted: Pose) -> Request:
        """The change that gives one end of the clip another pose and fades out into it. What is not measured stays as it is."""
        changes, most = [], 0.0
        unmeasured = self._face_bones()
        with Glb(self._glb) as opened:
            for bone, (turn, place) in pose.items():
                if bone in unmeasured:
                    continue
                change: dict[str, Any] = {"bone": bone}
                degrees, way = angle(turn, wanted[bone][0]), wanted[bone][1] - place
                if degrees > SAME_TURN:
                    change["rotation"] = turn_between(turn, wanted[bone][0]).tolist()
                if np.abs(way).max() > SAME_MOVE:
                    distance = float(np.linalg.norm(opened.parent_axes(bone) @ way))
                    if distance > MOST_MOVE:
                        raise NoFix(
                            f"{bone} is {distance:.2f} m from where it has to be. The clip may travel on purpose, and to close that"
                            " would take its way out."
                        )
                    change["translation"] = way.tolist()
                if len(change) > 1:
                    changes.append(change)
                    most = max(most, degrees)
                if degrees > MOST_TURN:
                    raise NoFix(
                        f"{bone} is turned {degrees:.0f}° from where it has to be. More than {MOST_TURN:g}° is another pose, which"
                        " has to be made by eye."
                    )
        if not changes:
            raise NoFix("No bone differs between the two poses, so what differs cannot be changed here.")
        half = max(1, math.floor(self._last / 2))
        blend = min(half, MOST_BLEND, max(2 * LEAST_BLEND, math.ceil(most / BLEND_SPEED)))
        return pose_request(changes, {"mode": "range", "start": math.floor(frame + 1e-3), "end": math.ceil(frame - 1e-3), "blend": blend})

    def _face_bones(self) -> set[str]:
        """The bones that the checker leaves out when it compares two poses, by the config it runs with."""
        events = self._events if self._events.is_file() else None
        _script, config = self._parts.checker.files(self._model_id, self._glb, events, self._folder / "config.json")
        return set(read_json(config).get("jaw", {}).get("face_bones", []))

    def _mend_key(self) -> tuple[Request, list[str]]:
        """Put the one key that stands out between the two beside it."""
        bone = self._fault["parts"][0]
        with Glb(self._glb) as opened:
            found = bad_key(opened, self._clip, bone, self._fault["frame"], self._fps)
        if found is None:
            raise NoFix("The part does not come straight back after the jump, and which side of it is right has to be seen by eye.")
        frame, turn = found
        span = {"mode": "frame", "frame": frame, "blend": 1}
        request = self._first_right(iter([pose_request([{"bone": bone, "rotation": turn.tolist()}], span)]))
        return request, [f"{bone} stands out on frame {frame} alone. It gets the pose between frames {frame - 1} and {frame + 1}."]

    def _stretch(self) -> tuple[Request, list[str]]:
        """Make the wind-up of an attack last longer, and move what follows by as much."""
        stretch = stretch_of(self._fault)
        needed = self._fault["range"][0] - self._fault["value"]
        first, last = stretch
        fewest = max(1, math.ceil(needed * self._fps - 1e-6))
        if fewest > last - first:
            raise NoFix(
                f"The {last - first} frames before the blow would have to take {fewest} more. That is more than twice as long, and how"
                " the attack then looks has to be judged by eye. Turn on Retime to make it."
            )
        start = [[0, 0]] if first == 0 else [[0, 0], [first, first]]
        requests = ({"kind": "retime", "anchors": [*start, [last, last + more]]} for more in range(fewest, min(fewest + 4, last - first + 1)))
        request = self._first_right(requests)
        more = request["anchors"][-1][1] - last
        return request, [
            f"Frames {first} to {last}, the wind-up, take {last - first + more} frames in place of {last - first}.",
            f"Everything after them comes {more} {'frame' if more == 1 else 'frames'} later, with its events: the clip goes from"
            f" {whole(self._last):g} to {whole(self._last + more):g} frames.",
        ]

    def _move_event(self) -> tuple[Request, list[str]]:
        """Bring an event back into its clip, or write the clip's true length into its entry."""
        entry = read_json(self._events, {}).get("clips", {}).get(self._clip, {})
        if self._fault["what"] == "last frame":
            request = self._first_right(iter([{"kind": "events", "events": {"length": True}}]))
            return request, [f"The events file will say that {self._clip} ends at frame {whole(self._last):g}, as it does, and not at {entry.get('last_frame'):g}."]
        frame = float(AT_FRAME.search(self._fault["text"])[1])
        name = self._fault["subject"]
        away = {place: abs(event["frame"] - frame) for place, event in enumerate(entry.get("events", [])) if event["event"] == name}
        place = min(away, key=away.get, default=None)
        if place is None or away[place] >= 0.01:
            raise NoFix("The event was not found in the events file.")
        # Of events with one name on one frame any can be moved, and then it is the last of their faults that goes.
        self._fault |= [fault for fault in self._before[self._clip] if fault["text"] == self._fault["text"]][-1]
        end = 0 if frame < 0 else math.floor(self._last + 1e-3)
        request = self._first_right(iter([{"kind": "events", "events": {"moves": [[place, end]]}}]))
        moved = read_json(self._folder / "events.json")["clips"][self._clip]["events"][place]
        if moved["event"] != name or not 0 <= moved["frame"] <= self._last + 1e-3:
            raise NoFix(f"{name} would still be outside the clip.")
        which = "first" if end == 0 else "last"
        return request, [f"{name} moves from frame {frame:g}, where {self._clip} is not playing, to frame {end}, its {which} one."]

    def _pose_lines(self, request: Request) -> list[str]:
        """Say which parts change, by how much and on which frames."""
        edit = self._make_edit(self._parts, self._model_id, self._clip, request["kind"], request)
        fade = f", fading in and out over {edit.span.blend} frames" if edit.span.blend > 1 else ""
        where = "the whole clip" if edit.span.mode == "clip" else edit.span.words()
        return [*(change.words() for change in edit.changes), f"On {where}{fade}."]


def pose_request(changes: list[dict[str, Any]], span: dict[str, Any]) -> Request:
    """A pose by hand as the page would send it."""
    return {"kind": "pose", "changes": changes, "span": span}


def overrun(fault: Fault) -> float:
    """How far a fault's value is past its limit, or 0 when it has no numbers."""
    value, allowed = fault.get("value"), fault.get("range")
    if value is None or not allowed:
        return 0.0
    low, high = allowed
    return max(0.0, low - value if low is not None else 0.0, value - high if high is not None else 0.0)


def as_before(before: list[Fault], after: list[Fault]) -> dict[str, Fault]:
    """What each fault after a change was before it, by its id. The fault of an event goes along when the event moves."""
    known, now = {fault["id"]: fault for fault in before}, {fault["id"] for fault in after}
    gone = [fault for fault in before if fault["id"] not in now]
    for fault in after:
        if fault["check"] == "events" and fault["id"] not in known:
            was = next((old for old in gone if all(old[key] == fault[key] for key in ("check", "what", "subject"))), None)
            if was is not None:
                gone.remove(was)
                known[fault["id"]] = was
    return known


def grown(before: float, after: float, step: float = 0.0) -> bool:
    """Whether an amount is larger than it was by more than rounding. `step` is that of a number that was written down."""
    return after > before * (1 + ROUNDING) + 1e-3 + step


def is_worse(was: Fault, now: Fault) -> bool:
    """Whether a fault that was there before is worse in any way: farther past its limit, larger, or on more frames.

    One whose sentence says something else than before cannot be compared, and counts as worse.
    """
    (words, before), (words_now, after) = (read_amounts(fault["check"], fault["text"]) for fault in (was, now))
    if words != words_now or (now["what"] == "skin" and not set(now["parts"]) <= set(was["parts"])):
        return True
    past = overrun(was), overrun(now)
    if grown(*past) or (not any(past) and grown(*(abs(fault.get("value") or 0.0) for fault in (was, now)))):
        return True
    for (one, step), (other, step_now) in zip(before, after):
        is_too_little = says_too_little(was, one, step) or says_too_little(now, other, step_now)
        if not is_too_little and grown(one, other, max(step, step_now)):
            return True
    return now["what"] not in WARNINGS and any(grown(*counts) for counts in frame_counts(was, now))


def says_too_little(fault: Fault, number: float, step: float) -> bool:
    """Whether a number in a fault's sentence is its value, rounded, and that is less than it has to be: growing is good then."""
    lowest = (fault["range"] or [None])[0]
    is_below = lowest is not None and fault.get("value") is not None and fault["value"] < lowest
    return is_below and abs(abs(number) - abs(fault["value"])) <= (step or 1) / 2 + 1e-9


def frame_counts(was: Fault, now: Fault) -> Iterator[tuple[float, float]]:
    """How many frames a fault covered and covers: from the first to the last, by its sentence, and by what was measured."""
    faults = (was, now)
    first_to_last = [fault["frames"] or [0, 0] for fault in faults]
    yield tuple(last - first for first, last in first_to_last)
    yield tuple(listed_frames(fault["text"]) for fault in faults)
    measured = []
    for fault, (first, last) in zip(faults, first_to_last):
        series = fault.get("series") or {"frames": [], "values": []}
        measured.append([(frame, overrun({**fault, "value": value}), first <= frame <= last)
                         for frame, value in zip(series["frames"], series["values"])])
    # The checker lets pass a little past the limit, at least what it did not count as part of the fault.
    let_pass = max((past for rows in measured for _frame, past, is_inside in rows if not is_inside), default=0.0)
    yield tuple(len({math.floor(frame) for frame, past, _is_inside in rows if past > let_pass}) for rows in measured)
