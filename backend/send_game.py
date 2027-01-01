"""Send a version to the game: copy its files into the game folder and run the game's own bring-in command."""
import hashlib
import json
import os
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.common import LOGS, ForgeError
from backend.events_file import holds_calls
from backend.jobs import JobRunner
from backend.library import Library
from backend.model_details import check_game, place_in_game
from backend.settings import Settings

REPLACED = LOGS / "replaced"
KEPT_SECONDS = 7 * 24 * 3600
COMMAND_SECONDS = 300
LINES_SHOWN = 12
PLAN_LENGTH = 16
CALLS_READ_ONLY = "the app reads a game's calls file but does not write one. Leave the place of the events file empty."
NOT_AS_SHOWN = "What would be sent, or what is there now, is no longer what was shown. Nothing was sent. Look at it again."
CHANGED = (
    "Where this model goes in the game, what is there, or the command run there changed after this was queued. Nothing"
    " was sent. Look at it again, then send it."
)


class SendToGame:
    """Shows what sending would overwrite, and sends."""

    def __init__(self, library: Library, settings: Settings, jobs: JobRunner) -> None:
        """Keep the parts sending needs, and drop replaced files older than a week."""
        self._library = library
        self._settings = settings
        self._jobs = jobs
        for folder in REPLACED.glob("*"):
            if folder.is_dir() and time.time() - folder.stat().st_mtime > KEPT_SECONDS:
                shutil.rmtree(folder, ignore_errors=True)

    def check_place(self, model_id: str, game: dict[str, Any] | None) -> dict[str, str] | None:
        """Check where a model is to go in the game before it is saved; return it with full paths, or None when cleared."""
        place = check_game(game, self._settings.game_dir())
        if place:
            self._refuse_calls(model_id, self._library.record(model_id)["current"], place)
        return place

    def _refuse_calls(self, model_id: str, number: int, place: dict[str, str]) -> None:
        """Refuse a place for the events file when the version's events were calls, or when a calls file is there."""
        if "events_to" not in place or not (self._library.version_folder(model_id, number) / "events.json").is_file():
            return
        if self._library.info(model_id, number).get("events_from_calls"):
            raise ForgeError(f"The events of this model came from its game's calls, and {CALLS_READ_ONLY}")
        if holds_calls(Path(place["events_to"])):
            raise ForgeError(f"{place['events_to']} holds a game's calls, and {CALLS_READ_ONLY}")

    def preview(self, model_id: str, number: int | None) -> dict[str, Any]:
        """What sending a version would write and run, and whether its events stay behind. Nothing is changed.

        `events_from_calls` says that the events came from the game's own calls file, which is why they have to stay.
        `plan` is a short text that stands for all of it, and for what is at the targets now.
        """
        record = self._library.record(model_id)
        game_dir = self._settings.game_dir()
        # Checked again here, because the game folder may have changed since the targets were set.
        game = check_game(place_in_game(record, game_dir), game_dir)
        if game is None:
            raise ForgeError("This model has no place in the game yet. Set where its GLB goes first.")
        version = record["current"] if number is None else number
        if version == record.get("pending"):
            raise ForgeError("This version waits for a decision. Accept it before sending it.", 409)
        folder = self._library.version_folder(model_id, version)
        self._refuse_calls(model_id, version, game)
        files = [describe_file("glb", folder / "model.glb", Path(game["glb_to"]))]
        has_events = (folder / "events.json").is_file()
        if "events_to" in game and has_events:
            files.append(describe_file("events", folder / "events.json", Path(game["events_to"])))
        command = game.get("then_run")
        run_in = game.get("run_in", str(Path(game_dir).resolve())) if command else None
        not_sent = has_events and "events_to" not in game
        there = [(entry["what"], entry["to"], entry["bytes_now"], entry.pop("written_ns")) for entry in files]
        text = json.dumps([version, there, command, run_in])
        return {
            "version": version,
            "files": files,
            "then_run": command,
            "run_in": run_in,
            "events_not_sent": not_sent,
            "events_from_calls": bool(self._library.info(model_id, version).get("events_from_calls")),
            "plan": hashlib.sha256(text.encode()).hexdigest()[:PLAN_LENGTH],
        }

    def send(self, model_id: str, number: int | None, shown: str | None = None) -> str:
        """Queue the sending of a version and return the id of the job.

        `shown` is the `plan` of the preview that was looked at. When sending would now do anything else, it is refused.
        """
        plan = self.preview(model_id, number)
        if shown is not None and shown != plan["plan"]:
            raise ForgeError(NOT_AS_SHOWN, 409)
        name = self._library.record(model_id)["name"]

        def work(jobs: JobRunner, job_id: str) -> dict[str, Any]:
            """Copy the files, then run the command."""
            jobs.step("Copying")
            # Looked at again now: the wait for the job's turn may have been long.
            plan_now = self.preview(model_id, plan["version"])
            if plan_now["plan"] != plan["plan"]:
                raise ForgeError(CHANGED, 409)
            kept_in = REPLACED / f"{datetime.now():%Y%m%d-%H%M%S}-{job_id}"
            written = [put_file(entry, kept_in) for entry in plan_now["files"]]
            jobs.tell(written=written)
            return {"version": plan["version"], "written": written, "command": self._run(plan, job_id)}

        return self._jobs.add("send", model_id, f"Send {name}, version {plan['version']}, to the game", work, step=None)

    def _run(self, plan: dict[str, Any], job_id: str) -> dict[str, Any] | None:
        """Run the bring-in command, when there is one; a failure says that the files stay."""
        if not plan["then_run"]:
            return None
        self._jobs.step("Running the game's command")
        log = LOGS / f"send-{job_id}.log"
        try:
            code = self._jobs.run_program(plan["then_run"], log, dict(os.environ), Path(plan["run_in"]), None, COMMAND_SECONDS)
        except ForgeError as error:
            raise ForgeError(f"The files were copied and stay in the game, but the command did not finish: {error.message}") from error
        lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-LINES_SHOWN:]
        self._jobs.tell(lines=lines)
        if code != 0:
            last = lines[-1] if lines else "it wrote nothing"
            raise ForgeError(f"The files were copied and stay in the game, but the command failed (code {code}): {last}")
        return {"code": code, "lines": lines, "log": str(log)}


def describe_file(what: str, source: Path, target: Path) -> dict[str, Any]:
    """One file that would be written, and what is there now. `written_ns` is the exact time that was written."""
    now = target.stat() if target.is_file() else None
    return {
        "what": what,
        "from": str(source),
        "to": str(target),
        "bytes": source.stat().st_size,
        "exists": now is not None,
        "bytes_now": now.st_size if now else None,
        "modified": f"{datetime.fromtimestamp(now.st_mtime).astimezone():%Y-%m-%dT%H:%M:%S%z}" if now else None,
        "written_ns": now.st_mtime_ns if now else None,
    }


def put_file(entry: dict[str, Any], kept_in: Path) -> dict[str, Any]:
    """Copy one file to its target in one step, keeping a copy of the file it replaces."""
    source, target = Path(entry["from"]), Path(entry["to"])
    kept = None
    draft = target.with_name(f".{target.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file():
            kept_in.mkdir(parents=True, exist_ok=True)
            kept = kept_in / target.name
            shutil.copy2(target, kept)
        shutil.copyfile(source, draft)
        os.replace(draft, target)
    except OSError as error:
        draft.unlink(missing_ok=True)
        raise ForgeError(f"{target} could not be written: {error.strerror}.") from error
    return {"what": entry["what"], "to": str(target), "bytes": entry["bytes"], "replaced": str(kept) if kept else None}
