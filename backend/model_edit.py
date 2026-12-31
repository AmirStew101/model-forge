"""A note on the model itself: the AI works on the mesh or the rig, and the clips are put back onto its result."""
import shutil
from pathlib import Path
from typing import Any

from backend.ai import AiEdit
from backend.ai_workspace import write_model_brief
from backend.clip_edit import Parts
from backend.common import ForgeError, named
from backend.compare import compare_files
from backend.glb import Glb
from backend.glb_model import describe_nodes, moved_bones
from backend.glb_splice import BONE_PATHS, bring_clips
from backend.scope_lock import SCRIPTS, job_engine

NOT_COMPARED = "Run the audit first, so the app knows whether the Blender file matches the GLB."


class ModelEdit(AiEdit):
    """Sends a note about the model to the AI and takes its whole Blender file, but for the clips."""

    def __init__(self, parts: Parts, model_id: str, note: dict[str, Any]) -> None:
        """Say what the job is about; the note names no clip."""
        super().__init__(parts, model_id, note)
        self.title = f"AI edit of {self.record['name']}"
        self.label = "AI: the model"

    def refuse_losses(self) -> None:
        """Refuse to start from a Blender file that does not match the GLB, or that nobody has compared with it."""
        behind = self.parts.library.blend_behind(self.model_id, self.number)
        if behind is None:
            raise ForgeError(NOT_COMPARED, 409, losses=None)
        if behind:
            raise ForgeError(behind[0], 409, losses=behind)

    def _write_brief(self, job: Path, programs: dict[str, str], has_checker: bool) -> None:
        """Write the brief for work on the model."""
        clips = [clip["name"] for clip in self.info["clips"]]
        write_model_brief(job, self.note, clips, self.info["fps"], programs, has_checker, self.hide_name, self._provider().brief_rules)

    def _collect(self, job: Path, own: Path) -> dict[str, Any]:
        """Export the AI's model and put the current version's clips onto it, in the Blender file and in the GLB."""
        lost = self._lost_bones(job / "out" / "model.blend")
        has_clips = bool(self.info["clips"])
        put_back = self._take_model(job / "out" / "model.blend", own, has_clips and not lost)
        remarks: list[str] = []
        if has_clips and not lost:
            shapeless = bring_clips(own / "made.glb", self.glb, own / "model.glb")
            if shapeless:
                remarks.append(f"The clips no longer move the shape keys of {named(shapeless)}, because their number changed.")
        else:
            shutil.move(own / "made.glb", own / "model.glb")
        remarks += self._differences(own / "model.glb", lost) + self._losses(own / "model.glb")
        if self.events:
            shutil.copyfile(self.events, own / "events.json")
        return {"put_back": put_back, "remarks": remarks, "whole_model": True}

    def _lost_bones(self, blend: Path) -> list[str]:
        """The things the clips move that the AI's file no longer has under their names."""
        moved = set()
        with Glb(self.glb) as glb:
            for animation in glb.animations:
                moved |= {channel.node for channel in animation.channels if channel.path in BONE_PATHS}
        if not moved:
            return []
        with job_engine(self.parts.jobs, self.blender, blend) as engine:
            names = engine.call("run_script", path=str(SCRIPTS / "node_names.py"), changes=False)
        return sorted(moved - set(names))

    def _take_model(self, blend: Path, own: Path, keep_clips: bool) -> list[str]:
        """Save the AI's Blender file with the clips as they were, and export the model.

        Returns the clips that had to be put back. When they cannot be, the AI's own are exported with the model.
        """
        put_back: list[str] = []
        with job_engine(self.parts.jobs, self.blender, blend) as engine:
            if keep_clips:
                args = {"other": str(own / "base.blend")}
                found = engine.call("run_script", path=str(SCRIPTS / "compare_actions.py"), args=args, changes=False)
                back = found["changed"] + found["added"]
                if back:
                    engine.call("replace_actions_from", blend=str(own / "base.blend"), actions=back)
                for name in found["removed"]:
                    engine.call("delete_action", name=name)
                put_back = sorted([*back, *found["removed"]])
            args = {"path": str(own / "made.glb"), "clips": not keep_clips}
            engine.call("run_script", path=str(SCRIPTS / "export_model.py"), args=args, changes=False)
            engine.call("save", blend=str(own / "model.blend"))
        return put_back

    def _differences(self, made: Path, lost: list[str]) -> list[str]:
        """Say how many clips are no longer the same, and why."""
        total = len(self.info["clips"])
        if total == 0:
            return []
        found = compare_files(self.glb, made)
        count = len(found["changed"]) + len(found["removed"])
        if lost:
            return [f"{count} of {total} clips differ and could not be put back, because these bones were renamed or removed: {named(lost)}."]
        if count:
            return [f"{count} of {total} clips differ."]
        return []

    def _losses(self, made: Path) -> list[str]:
        """Say what the current version has that the new one lacks: the delivery may hold more than its Blender file."""
        before, after = describe_nodes(self.glb), describe_nodes(made)
        remarks = []
        gone = sorted(name for name, node in before.items() if node["is_mesh"] and name not in after)
        if gone:
            remarks.append(f"These meshes are gone: {named(gone)}.")
        for key, what in (("triangles", "triangles"), ("shapes", "shape keys")):
            changed = [
                f"{name} ({node[key]} to {after[name][key]})"
                for name, node in sorted(before.items())
                if name in after and node[key] != after[name][key]
            ]
            if changed:
                remarks.append(f"The number of {what} changed on {named(changed)}.")
        moved = moved_bones(before, after)
        if moved:
            remarks.append(f"The rest pose changed on {named(moved)}; the clips still hold the old one.")
        return remarks
