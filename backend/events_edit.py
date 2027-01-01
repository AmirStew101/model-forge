"""A change of when a clip's events are, which leaves the motion as it is."""
import copy
import shutil
from pathlib import Path
from typing import Any

from backend.clip_edit import ClipEdit, Parts
from backend.clip_events import is_number, whole
from backend.common import ForgeError, write_json
from backend.library import read_events


class EventsEdit(ClipEdit):
    """Moves some events of a clip to other frames, or writes the clip's true length into its entry."""

    kind = "edit"
    needs_blender = False

    def __init__(self, parts: Parts, model_id: str, clip: str, change: Any) -> None:
        """Check the change: `moves` as [place in the list, new frame] pairs, `length` for the clip's own length."""
        super().__init__(parts, model_id, clip)
        described = read_events(self.events)["clips"] if self.events else {}
        if clip not in described:
            raise ForgeError(f"The events file says nothing about {clip}.")
        if not isinstance(change, dict):
            raise ForgeError("A change of events needs its moves or its length.")
        self.fps = self.info["fps"]
        self.end = self.clip_end(self.glb)
        self.entry = copy.deepcopy(described[clip])
        self.moves = self._checked_moves(change.get("moves") or [])
        words = []
        for place, frame in self.moves:
            event = self.entry["events"][place]
            words.append(f"{event['event']} {whole(event['frame']):g} to {whole(frame):g}")
            event["frame"] = whole(frame)
        self.sets_length = bool(change.get("length"))
        if self.sets_length:
            last = whole(self.end * self.fps)
            words.append(f"last frame {self.entry.get('last_frame', 'none')} to {last:g}")
            self.entry.update(last_frame=last, duration_seconds=round(self.end, 6))
        if not words:
            raise ForgeError("This changes no event.")
        self.summary = f"Events: {'; '.join(words)}"
        self.title = f"Events of {clip} on {self.record['name']}"
        self.label = f"Events: {clip}"
        self.job_details = {"clip": clip, "summary": self.summary}

    def _checked_moves(self, moves: Any) -> list[tuple[int, float]]:
        """The moves, each of an event the clip has to a frame inside it."""
        count = len(self.entry.get("events", []))
        last = self.end * self.fps
        for move in moves:
            is_pair = isinstance(move, list) and len(move) == 2 and type(move[0]) is int and is_number(move[1])
            if not is_pair or not 0 <= move[0] < count:
                raise ForgeError("Each move must be the place of an event in the clip's list and its new frame.")
            if not 0 <= move[1] <= last + 0.01:
                raise ForgeError(f"Frame {move[1]:g} is not inside the clip, which ends at frame {whole(last):g}.")
        return [(place, frame) for place, frame in moves]

    def make(self, job_id: str, own: Path) -> dict[str, Any]:
        """Keep the model and its Blender file as they are, and write the changed events."""
        self.parts.jobs.step("Applying")
        blend = self.parts.library.blend_for(self.model_id, self.number)
        if blend is not None:
            shutil.copyfile(blend, own / "model.blend")
        edit = {"kind": "events", "moves": self.moves, "length": self.sets_length, "summary": self.summary}
        return {"note": None, "edit": edit, "put_back": [], "remarks": self.deliver(own)}

    def deliver(self, own: Path) -> list[str]:
        """Copy the GLB and write the events file, in which only this clip's entry differs."""
        shutil.copyfile(self.glb, own / "model.glb")
        events = read_events(self.events)
        write_json(own / "events.json", {**events, "clips": {**events["clips"], self.clip: self.entry}})
        return []
