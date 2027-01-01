"""A note for the AI: it works on a copy of the current version, and only the note's clip is taken from its result."""
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

from backend.ai_providers import PROVIDERS
from backend.ai_providers.base import Outcome, Provider, Task
from backend.ai_workspace import AiWorkspace, write_brief
from backend.clip_edit import ClipEdit, Parts
from backend.clip_events import GIVEN, RETURNED, follow_events
from backend.common import LOGS, ForgeError, write_json
from backend.glb import Glb
from backend.library import read_events
from backend.scope_lock import make_work_file, put_clip, samples_needed, take_clip

REASON_LENGTH = 400
# How often a run that ended at a refused action is taken up again, for a program that says how.
REFUSAL_TRIES = 3
WANTED = ("model.blend", "REPORT.md")


def missing_from(job: Path) -> list[str]:
    """The files a job's AI has to leave and has not left."""
    return [name for name in WANTED if not (job / "out" / name).is_file()]


def read_text(path: Path, length: int) -> str:
    """The start of a text the AI left, or nothing when it left none."""
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8-sig", errors="replace")[:length].strip()


def blender_python(blender: str) -> str:
    """The Python that comes with Blender, whose path holds nothing personal and which has numpy."""
    found = sorted(Path(blender).parent.glob("*/python/bin/python.exe"))
    if not found:
        raise ForgeError(f"There is no Python beside Blender at {blender}. Change Blender's path in the settings.")
    return str(found[-1])


def workspace_of(parts: Parts, model_id: str) -> AiWorkspace:
    """The AI's folder for a model."""
    settings = parts.settings.all()
    return AiWorkspace(settings["ai_workspace_root"], model_id, settings["hide_user_name"])


class AiEdit(ClipEdit):
    """Sends a note to the AI and takes the clip from what comes back."""

    kind = "ai"

    def __init__(self, parts: Parts, model_id: str, note: dict[str, Any]) -> None:
        """Refuse a note that is done or whose bones the current version does not have."""
        if note["status"] == "done":
            raise ForgeError("This note is done. Open it again to send it.")
        super().__init__(parts, model_id, note["clip"])
        self.note = note
        self._check_bones()
        self.title = f"AI edit of {self.clip} on {self.record['name']}"
        self.label = f"AI: {self.clip}"
        self.job_details = {"note": note["id"], "clip": self.clip}

    @property
    def hide_name(self) -> bool:
        """Whether the user's name is to be kept from the AI."""
        return self.parts.settings.all()["hide_user_name"]

    def queued(self) -> None:
        """Mark the note as being worked on."""
        self.parts.notes.follow_job(self.model_id, self.note["id"], "in_work", None)

    def dropped(self, result: str) -> None:
        """Open the note again."""
        self.parts.notes.follow_job(self.model_id, self.note["id"], "open", result)

    def make(self, job_id: str, own: Path) -> dict[str, Any]:
        """Prepare the AI's folder, run it, and make the result's files from its clip alone."""
        self.note = self.parts.notes.get(self.model_id, self.note["id"])
        job = self._prepare(own)
        self.parts.jobs.step("AI working")
        self._run_ai(job_id, job)
        self.parts.jobs.step("Taking the clip")
        result = self._collect(job, own)
        shutil.copyfile(job / "out" / "REPORT.md", own / "report.md")
        return {"note": self.note["id"], "ai_job": job.name, **result}

    def _check_bones(self) -> None:
        """Refuse a scope with bones the current version does not have."""
        with Glb(self.glb) as glb:
            nodes = {node.get("name") for node in glb.doc["nodes"]}
        unknown = [bone for bone in self.note["scope"].get("bones") or [] if bone not in nodes]
        if unknown:
            raise ForgeError(f"The current version has no bone called {', '.join(unknown)}.")

    def _prepare(self, own: Path) -> Path:
        """Make the job's folder with the working file and the brief, and keep the starting file out of its reach."""
        parts = self.parts
        script, config = None, None
        # A note on the model itself is not checked, so a config worked out for the checker would tell its AI nothing.
        is_checked = self.clip is not None and not parts.checker.has_nothing_to_check(self.model_id, self.glb)
        if is_checked or self.record["source"]["checker_config"]:
            script, config = parts.checker.files(self.model_id, self.glb, self.events, own / "limits.json")
        workspace = workspace_of(parts, self.model_id)
        workspace.tidy()
        workspace.prepare(script, config, self.events)
        job = workspace.new_job()
        fps = self.info["fps"]
        blend = parts.library.blend_for(self.model_id, self.number)
        make_work_file(parts.jobs, self.blender, blend, self.glb, fps, job / "work.blend", workspace.hide_name)
        shutil.copyfile(blend or job / "work.blend", own / "base.blend")
        shutil.copyfile(self.glb, job / "before.glb")
        workspace.check_models(job)
        programs = {"python": blender_python(self.blender), "blender": self.blender}
        self._write_brief(job, programs, config is not None)
        if self._session() is None and self._changed_ai():
            workspace.name_earlier_jobs(job)
        return job

    def _session(self) -> str | None:
        """The conversation to go on with: the model's own, when the chosen AI started it."""
        record = self.parts.library.record(self.model_id)
        return record.get("ai_session") if self._started_by(record) == self._provider().id else None

    def _changed_ai(self) -> bool:
        """Whether the earlier jobs are unknown to the chosen AI, which then is told where they are."""
        record = self.parts.library.record(self.model_id)
        return self._started_by(record) != self._provider().id or not self._provider().can_continue

    def _started_by(self, record: dict[str, Any]) -> str:
        """The AI that started the model's conversation; before there was a choice it was Codex."""
        return record.get("ai_provider", "codex")

    def _provider(self) -> Provider:
        """The chosen AI."""
        problem = self.parts.settings.ai_problem()
        if problem:
            raise ForgeError(problem, 409)
        return PROVIDERS[self.parts.settings.all()["ai_provider"]]

    def _write_brief(self, job: Path, programs: dict[str, str], has_checker: bool) -> None:
        """Write the brief for work on the note's clip, with the clip's own events entry when it has one."""
        clip = next(clip for clip in self.info["clips"] if clip["name"] == self.clip)
        described = read_events(self.events)["clips"] if self.events else {}
        has_entry = self.clip in described
        if has_entry:
            write_json(job / GIVEN, described[self.clip])
        rules = self._provider().brief_rules
        write_brief(job, self.note, clip, self.info["fps"], programs, has_checker, self.events is not None, has_entry, self.hide_name, rules)

    def _run_ai(self, job_id: str, job: Path) -> None:
        """Have the chosen AI do the brief, in the model's own conversation when it has one."""
        parts, provider = self.parts, self._provider()
        settings, session = parts.settings.all(), self._session()
        log = LOGS / f"ai-{job_id}.log"
        task = Task(
            program=parts.settings.ai_state(provider.id).program or "",
            model=settings[f"ai.{provider.id}.model"],
            effort=settings.get(f"ai.{provider.id}.effort", ""),
            command=settings.get(f"ai.{provider.id}.command", ""),
            workspace=workspace_of(parts, self.model_id).folder,
            job=job,
            log=log,
            session=session,
            tools=[blender_python(self.blender), self.blender],
            trust_folder=bool(settings.get(f"ai.{provider.id}.trust_folder", False)),
        )
        outcome = Outcome()
        LOGS.mkdir(parents=True, exist_ok=True)
        try:
            for _ in range(1 + REFUSAL_TRIES):
                code = parts.jobs.run_program(provider.command(task), log, provider.environment(task), task.workspace, task.brief)
                outcome = provider.read(task)
                reminder = provider.after_refusal(outcome) if missing_from(job) else None
                if reminder is None:
                    break
                task = replace(task, session=outcome.session, reminder=reminder)
        finally:
            if log.is_file():
                outcome = provider.read(task)
            # A conversation that could not be continued is forgotten, so that the next job starts a new one.
            parts.library.set_session(self.model_id, outcome.session, provider.id)
        self._check_result(job, log, code, outcome)

    def _check_result(self, job: Path, log: Path, code: int, outcome: Outcome) -> None:
        """Fail the job, saying why, when the AI did not finish it."""
        said = outcome.said or "nothing"
        missing = missing_from(job)
        if missing and outcome.refused:
            raise ForgeError(
                f"{self._provider().name} was not allowed to do what the job needs: {'; '.join(outcome.refused[:3])}. "
                f"Allow it in that program's own settings, or choose another AI. It said: {said}"
            )
        if code != 0 or outcome.has_failed:
            reason = self._provider().stopped_because(code, workspace_of(self.parts, self.model_id).folder)
            raise ForgeError(reason or f"The AI stopped with code {code}. It said: {said} Its output is in {log}")
        if missing:
            raise ForgeError(f"The AI left no {' and no '.join(missing)}. It said: {said}")

    def _collect(self, job: Path, own: Path) -> dict[str, Any]:
        """Make the new version's files from the current ones and the note's clip alone."""
        differences = take_clip(
            self.parts.jobs,
            self.blender,
            own / "base.blend",
            job / "out" / "model.blend",
            self.clip,
            self.note["scope"].get("bones") or [],
            samples_needed(self.glb, self.clip, self.info["fps"]),
            own,
        )
        if self.clip in differences["removed"]:
            raise ForgeError(f"The AI's file no longer has the clip {self.clip}.")
        tracks, remarks = 0, []
        if self.clip in differences["changed"]:
            tracks, remarks = put_clip(self.glb, own, self.clip, own / "model.glb")
        if tracks == 0:
            said = read_text(job / "out" / "REPORT.md", REASON_LENGTH)
            raise ForgeError(f"The AI left {self.clip} as it was. Its report says: {said or 'nothing'}")
        outside = {name for names in differences.values() for name in names} - {self.clip}
        remarks += self._follow_events(job, own, length_changed=bool(remarks))
        return {"put_back": sorted(outside), "remarks": remarks}

    def _follow_events(self, job: Path, own: Path, length_changed: bool) -> list[str]:
        """Write the new version's events file when the current one has any, and return what to tell the user."""
        if self.events is None:
            return []
        events = read_events(self.events)
        if self.clip not in events["clips"]:
            shutil.copyfile(self.events, own / "events.json")
            return []
        end = self.clip_end(own / "model.glb")
        returned = job / "out" / RETURNED
        return follow_events(events, self.clip, self.info["fps"], returned, end, length_changed, own / "events.json")
