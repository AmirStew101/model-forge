"""Edits of a clip, by the AI or by hand: the job that makes one, and the decision to keep its result or not."""
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

from backend.ai import AiEdit, read_text, workspace_of
from backend.checker import Checker
from backend.checker_report import merge_faults
from backend.clip_edit import ClipEdit, Parts
from backend.common import WORKSPACE, ForgeError, write_json
from backend.events_edit import EventsEdit
from backend.fault_fix import FaultFixes
from backend.jobs import JobRunner
from backend.library import Library
from backend.model_edit import ModelEdit
from backend.notes import Notes
from backend.pose_edit import PoseEdit
from backend.retime_edit import RetimeEdit
from backend.settings import Settings

KINDS = (AiEdit.kind, RetimeEdit.kind)
REPORT_LENGTH = 100_000
WORK_PREFIX = ".edit-"
NO_FAULTS: dict[str, Any] = {"ran": False, "clips": {}, "accepted": {}}


def hand_edit(parts: Parts, model_id: str, clip: str, kind: str, values: dict[str, Any]) -> ClipEdit:
    """An edit made by hand, from what the page sent for its kind."""
    if kind == "retime":
        return RetimeEdit(parts, model_id, clip, values.get("anchors"))
    if kind == "pose":
        return PoseEdit(parts, model_id, clip, values.get("changes"), values.get("span"))
    if kind == "events":
        return EventsEdit(parts, model_id, clip, values.get("events"))
    raise ForgeError(f"There is no edit of the kind {kind}.")


class Edits:
    """Queues edits and keeps or puts aside what comes back."""

    def __init__(self, library: Library, notes: Notes, settings: Settings, jobs: JobRunner, checker: Checker) -> None:
        """Keep the parts a job needs, open the notes of jobs that were cut short, and clear out what is too old."""
        self._parts = Parts(library, notes, settings, jobs, checker)
        self._lock = threading.Lock()
        known = {model["id"] for model in library.models()}
        for job in jobs.cut_short:
            if job["kind"] == AiEdit.kind and job["model"] in known:
                notes.follow_job(job["model"], job["note"], "open", "failed")
        library.drop_old_rejected()
        for folder in WORKSPACE.glob(f"{WORK_PREFIX}*"):
            shutil.rmtree(folder, ignore_errors=True)
        for model_id in known:
            workspace_of(self._parts, model_id).tidy()

    # What the user does -------------------------------------------------------------------------

    def send(self, model_id: str, note_id: str, accept_losses: bool) -> str:
        """Queue a note for the AI and return the id of the job.

        A note on the model starts from the Blender file, so what that file lacks must be known and accepted.
        """
        note = self._parts.notes.get(model_id, note_id)
        problem = self._parts.settings.ai_problem()
        if problem:
            raise ForgeError(problem, 409)
        with self._lock:
            self._refuse_unless_free(model_id)
            if note["clip"] is not None:
                return self._queue(AiEdit(self._parts, model_id, note))
            edit = ModelEdit(self._parts, model_id, note)
            if not accept_losses:
                edit.refuse_losses()
            return self._queue(edit)

    def edit(self, model_id: str, version: int, clip: str, kind: str, values: dict[str, Any]) -> str:
        """Queue an edit made by hand on a clip of the current version and return the id of the job."""
        with self._lock:
            self._refuse_unless_free(model_id)
            edit = hand_edit(self._parts, model_id, clip, kind, values)
            if version != edit.number:
                raise ForgeError(f"Only the current version, {edit.number}, can be edited.")
            return self._queue(edit)

    def pending(self, model_id: str) -> dict[str, Any] | None:
        """The result that waits for a decision, with what to judge it by."""
        library = self._parts.library
        number = library.pending_number(model_id)
        if number is None:
            return None
        info = library.info(model_id, number)
        return {
            "version": number,
            "base": info["base"],
            "clip": info["clip"],
            "note": info["note"],
            "edit": info.get("edit"),
            "whole_model": info.get("whole_model", False),
            "report": read_text(library.version_folder(model_id, number) / "report.md", REPORT_LENGTH),
            "put_back": info["put_back"],
            "remarks": info["remarks"],
            "faults": self._parts.checker.faults.shown(model_id, number),
        }

    def accept(self, model_id: str) -> None:
        """Make the result current; the note it came from, if any, is done."""
        self.refuse_while_working(model_id)
        number = self._parts.library.accept_pending(model_id)
        info = self._parts.library.info(model_id, number)
        self._parts.checker.faults.settle(model_id, number, list(self._parts.checker.results(model_id, number)["clips"]))
        if info["note"] is not None:
            self._parts.notes.follow_job(model_id, info["note"], "done", "accepted")
            workspace_of(self._parts, model_id).drop_large_files(info["ai_job"])

    def reject(self, model_id: str, reply: str) -> None:
        """Put the result aside; the note it came from, if any, is opened again with the user's line added."""
        self.refuse_while_working(model_id)
        library = self._parts.library
        number = library.waiting_version(model_id)
        info = library.info(model_id, number)
        self._parts.checker.forget(model_id, number)
        library.reject_pending(model_id)
        if info["note"] is not None:
            self._parts.notes.reject(model_id, info["note"], reply, info["ai_job"])

    def cancel(self, job_id: str) -> dict[str, Any]:
        """Cancel a job; the note of one that had not started is opened again here."""
        job = self._parts.jobs.cancel(job_id)
        if job["kind"] == AiEdit.kind and job["started"] is None:
            self._parts.notes.follow_job(job["model"], job["note"], "open", "cancelled")
        return job

    def refuse_while_working(self, model_id: str) -> None:
        """Refuse what would change the versions under a running edit."""
        if self._parts.jobs.busy_with(model_id, (AiEdit.kind,)):
            raise ForgeError("The AI is working on this model. Wait for it or cancel it.", 409)
        if self._parts.jobs.busy_with(model_id, KINDS):
            raise ForgeError("An edit of this model is being made. Wait for it or cancel it.", 409)

    def plan_fix(self, model_id: str, version: int, clip: str, fault: str) -> str:
        """Queue the working out of a fix for a fault of the current version and return the id of the job."""
        with self._lock:
            self._refuse_unless_free(model_id)
            return FaultFixes(self._parts, hand_edit).start(model_id, version, clip, fault)

    def remove_workspace(self, model_id: str) -> None:
        """Delete the AI's folder of a model that was removed."""
        workspace_of(self._parts, model_id).remove()

    # The job ------------------------------------------------------------------------------------

    def _refuse_unless_free(self, model_id: str) -> None:
        """Refuse a new edit while another runs or a result waits."""
        self.refuse_while_working(model_id)
        if self._parts.library.pending_number(model_id) is not None:
            raise ForgeError("A result is waiting. Accept or reject it first.", 409)

    def _queue(self, edit: ClipEdit) -> str:
        """Queue an edit and return the id of its job. Almost every kind of edit needs Blender."""
        if edit.needs_blender:
            self._parts.settings.blender()
        def work(jobs: JobRunner, job_id: str) -> dict[str, Any]:
            """Make the edit when its turn comes, and tell it when that fails."""
            try:
                return self._run(job_id, edit)
            except BaseException:
                edit.dropped("cancelled" if jobs.cancelled else "failed")
                raise

        edit.queued()
        return self._parts.jobs.add(edit.kind, edit.model_id, edit.title, work, step=None, **edit.job_details)

    def _run(self, job_id: str, edit: ClipEdit) -> dict[str, Any]:
        """Make an edit's result, check it, and store it as the version that waits for a decision."""
        jobs, library = self._parts.jobs, self._parts.library
        with tempfile.TemporaryDirectory(prefix=WORK_PREFIX, dir=WORKSPACE, ignore_cleanup_errors=True) as name:
            own = Path(name)
            jobs.step("Preparing")
            result = edit.make(job_id, own)
            jobs.step("Checking")
            write_json(own / "check.json", self._check(job_id, edit, own, result["remarks"]))
            jobs.check_cancelled()
            details = {"base": edit.number, "clip": edit.clip, **result}
            files = {file: own / file for file in ("model.blend", "check.json", "report.md") if (own / file).is_file()}
            events = own / "events.json"
            version = library.add_pending(
                edit.model_id, own / "model.glb", events if events.is_file() else None, edit.label, details, files
            )
        library.comparison(edit.model_id, version, edit.number)
        shown = ("note", "edit", "whole_model", "put_back", "remarks")
        found = {key: result[key] for key in shown if key in result}
        return {"version": version, "base": edit.number, "clip": edit.clip, **found}

    def _check(self, job_id: str, edit: ClipEdit, own: Path, remarks: list[str]) -> dict[str, Any]:
        """Run the checker on the clip, if there is anything to check; when it cannot run, that is noted and the result kept."""
        glb, events = own / "model.glb", own / "events.json"
        if edit.clip is None or self._parts.checker.has_nothing_to_check(edit.model_id, glb):
            return NO_FAULTS
        try:
            return merge_faults(NO_FAULTS, self._parts.checker.measure(job_id, edit.model_id, glb, events, [edit.clip]))
        except ForgeError as error:
            self._parts.jobs.check_cancelled()
            remarks.append(f"The checks did not run: {error.message}")
            return NO_FAULTS
