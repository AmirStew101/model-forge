"""A pose by hand: some bones of a clip are turned or moved over some of its frames."""
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from backend.clip_edit import ClipEdit, Parts
from backend.common import ForgeError
from backend.fault_ways import angle
from backend.glb import Glb
from backend.glb_splice import own_pose, pose_clip
from backend.pose_change import Span, read_changes
from backend.scope_lock import pose_blend, samples_needed

BONES_SHOWN = 3
KIND_WORDS = {"face": "a face", "legs": "a legs", "upper_body": "an upper body"}
# How much farther from each other the ends of a loop must be, in degrees and as a share of the distance, to say so.
APART_TURN, APART_MOVE = 0.01, 0.001


class PoseEdit(ClipEdit):
    """Changes the pose of bones the user turned or moved in the view."""

    kind = "edit"

    def __init__(self, parts: Parts, model_id: str, clip: str, changes: Any, span: Any) -> None:
        """Check the changes and work out the line that says what was changed."""
        super().__init__(parts, model_id, clip)
        entry = next(entry for entry in self.info["clips"] if entry["name"] == clip)
        self.loops: bool = entry["loop"]
        self.fps = self.info["fps"]
        self.changes = read_changes(changes)
        self.span = Span(span, self.clip_end(self.glb) * self.fps)
        self._check_bones(entry["kind"])
        words = [change.words() for change in self.changes]
        if len(words) > BONES_SHOWN:
            words = [*words[:BONES_SHOWN], f"and {len(words) - BONES_SHOWN} more"]
        self.summary = f"{', '.join(words)}, {self.span.words()}"
        self.title = f"Pose {clip} on {self.record['name']}"
        self.label = f"Pose: {clip}"
        self.job_details = {"clip": clip, "summary": self.summary}

    def make(self, job_id: str, own: Path) -> dict[str, Any]:
        """Change the Blender file through the engine, and the delivered clip's own keys by the same rule."""
        jobs = self.parts.jobs
        base = self.own_blend(own)
        jobs.step("Applying")
        changes, span = [change.as_json() for change in self.changes], self.span.as_json()
        step = 1 / samples_needed(self.glb, self.clip, self.fps)
        pose = {"action": self.clip, "changes": changes, "span": span, "last": self.span.last, "step": step}
        pose_blend(jobs, self.blender, base, self.glb, self.fps, own / "model.blend", pose)
        jobs.step("Taking the clip")
        edit = {"kind": "pose", "changes": changes, "span": span, "summary": self.summary}
        return {"note": None, "edit": edit, "put_back": [], "remarks": self.deliver(own)}

    def deliver(self, own: Path) -> list[str]:
        """Change the delivered clip's own keys by the pose rule, and keep the events as they are."""
        pose_clip(self.glb, self.clip, self.changes, self.span, self.fps, own / "model.glb")
        if self.events:
            shutil.copyfile(self.events, own / "events.json")
        return self._remarks(own / "model.glb")

    def _check_bones(self, kind: str) -> None:
        """Refuse bones the model lacks, moves that go too far, and bones that neither this clip nor its kind moves."""
        with Glb(self.glb) as glb:
            nodes = glb.doc["nodes"]
            joints = {nodes[joint].get("name") for skin in glb.doc.get("skins", []) for joint in skin["joints"]}
            for change in self.changes:
                if change.bone in joints:
                    change.measure_move(glb.parent_axes(change.bone))
            keyed = {animation.name: {channel.node for channel in animation.channels} for animation in glb.animations}
        names = [change.bone for change in self.changes]
        unknown = [name for name in names if name not in joints]
        if unknown:
            raise ForgeError(f"The current version has no bone called {', '.join(unknown)}.")
        if kind not in KIND_WORDS:
            return
        if self.info["bone_sets"]:
            belonging = set(self.info["bone_sets"].get(kind, []))
        else:
            # Nothing lists the bones of a kind, so they are the ones its clips move.
            belonging = {bone for entry in self.info["clips"] if entry["kind"] == kind for bone in keyed[entry["name"]]}
        outside = [name for name in names if name not in belonging | keyed[self.clip]]
        if outside:
            verb = "is" if len(outside) == 1 else "are"
            raise ForgeError(f"{self.clip} is {KIND_WORDS[kind]} clip, and {', '.join(outside)} {verb} not part of it.")

    def _remarks(self, made: Path) -> list[str]:
        """Say when the ends of a loop were changed by different amounts and are farther from each other than they were.

        A change that brings them together, as the one that closes a loop does, is not remarked on.
        """
        first, last = self.span.weights(np.array([0.0, self.span.last]))
        if not self.loops or abs(first - last) <= 0.001:
            return []
        before, after = self._ends_apart(self.glb), self._ends_apart(made)
        for change in self.changes:
            (turn, move), (turn_now, move_now) = before[change.bone], after[change.bone]
            if turn_now > turn + APART_TURN or move_now > move * (1 + APART_MOVE) + 1e-6:
                return ["This clip loops, and its first and last pose no longer match."]
        return []

    def _ends_apart(self, glb: Path) -> dict[str, tuple[float, float]]:
        """How far each bone's first pose of the clip is from its last in a GLB: in degrees, and in the bone's own units."""
        start, end = (own_pose(glb, self.clip, frame, self.fps) for frame in (0.0, self.span.last))
        return {bone: (angle(turn, end[bone][0]), float(np.abs(place - end[bone][1]).max())) for bone, (turn, place) in start.items()}
