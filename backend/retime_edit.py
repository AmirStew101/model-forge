"""A retime by hand: the clip's keys, shape tracks and events all go through one time map."""
import shutil
from pathlib import Path
from typing import Any

from backend.clip_edit import ClipEdit, Parts
from backend.common import write_json
from backend.glb_splice import retime_clip
from backend.library import read_events
from backend.retimed_events import describe_retime, pointing_clips, retime_entry
from backend.scope_lock import retime_blend
from backend.time_map import TimeMap


class RetimeEdit(ClipEdit):
    """Moves a clip's time through anchors that the user dragged on the timeline."""

    kind = "edit"

    def __init__(self, parts: Parts, model_id: str, clip: str, anchors: Any) -> None:
        """Check the anchors and work out the line that says what moves."""
        super().__init__(parts, model_id, clip)
        self.map = TimeMap(anchors)
        self.fps = self.info["fps"]
        described = read_events(self.events)["clips"] if self.events else {}
        self.last = next(entry["frames"] for entry in self.info["clips"] if entry["name"] == clip)
        self.summary = describe_retime(described.get(clip, {}), self.map, self.fps, self.last)
        self.title = f"Retime {clip} on {self.record['name']}"
        self.label = f"Retime: {clip}"
        self.job_details = {"clip": clip, "summary": self.summary}

    def make(self, job_id: str, own: Path) -> dict[str, Any]:
        """Retime the Blender file with the engine, and the delivered clip's own keys by the same map."""
        jobs = self.parts.jobs
        base = self.own_blend(own)
        jobs.step("Applying")
        retime_blend(jobs, self.blender, base, self.glb, self.fps, own / "model.blend", self.clip, self.map.anchors)
        jobs.step("Taking the clip")
        edit = {"kind": "retime", "anchors": self.map.anchors, "summary": self.summary}
        return {"note": None, "edit": edit, "put_back": [], "remarks": self.deliver(own)}

    def deliver(self, own: Path) -> list[str]:
        """Move the delivered clip's own keys and its events by the map."""
        turns = [old / self.fps for old, _new in self.map.anchors]
        retime_clip(self.glb, self.clip, lambda times: self.map.seconds(times, self.fps), turns, own / "model.glb")
        return self._retime_events(own)

    def _retime_events(self, own: Path) -> list[str]:
        """Write the new version's events file, in which only this clip's entry differs, and return the remarks."""
        if self.events is None:
            return []
        events = read_events(self.events)
        if self.clip not in events["clips"]:
            shutil.copyfile(self.events, own / "events.json")
            return []
        end = self.clip_end(own / "model.glb")
        entry, remarks = retime_entry(events["clips"][self.clip], self.map, self.fps, self.last, end)
        pointing = pointing_clips(events["clips"], self.clip, self.map)
        if pointing:
            remarks.append(f"These clips name a frame of this one that has moved: {', '.join(pointing)}.")
        write_json(own / "events.json", {**events, "clips": {**events["clips"], self.clip: entry}})
        return remarks
