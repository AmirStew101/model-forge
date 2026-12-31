"""The notes written on a model's clips."""
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from backend.common import ForgeError, new_id, now, read_json, write_json
from backend.library import Library

STATUSES = ("open", "in_work", "done")


class Notes:
    """Reads and changes each model's notes.json."""

    def __init__(self, library: Library) -> None:
        """Keep the library, which knows where each model is."""
        self._library = library
        self._lock = threading.Lock()

    def _file(self, model_id: str) -> Path:
        """Where a model's notes are kept."""
        return self._library.folder(model_id) / "notes.json"

    def all(self, model_id: str) -> list[dict[str, Any]]:
        """Every note on a model, oldest first."""
        return [{"last_result": None, "replies": [], **note} for note in read_json(self._file(model_id), [])]

    def unfinished(self, model_id: str) -> Counter[str | None]:
        """How many notes each clip has that are not done; those on the model itself are under None."""
        return Counter(note["clip"] for note in self.all(model_id) if note["status"] != "done")

    def get(self, model_id: str, note_id: str) -> dict[str, Any]:
        """One note."""
        return self._find(self.all(model_id), note_id)

    def follow_job(self, model_id: str, note_id: str, status: str, last_result: str | None) -> None:
        """Move a note on as its AI job goes; a note deleted meanwhile is let go."""
        self._change_quietly(model_id, note_id, {"status": status, "last_result": last_result})

    def reject(self, model_id: str, note_id: str, reply: str, ai_job: str) -> None:
        """Open a note again after its result was rejected, with the line the user added about that attempt."""
        replies = self.get(model_id, note_id)["replies"] if self._has(model_id, note_id) else []
        if reply.strip():
            replies = [*replies, {"text": reply.strip(), "created": now(), "ai_job": ai_job}]
        self._change_quietly(model_id, note_id, {"status": "open", "last_result": "rejected", "replies": replies})

    def _has(self, model_id: str, note_id: str) -> bool:
        """Whether the note still exists."""
        return any(note["id"] == note_id for note in self.all(model_id))

    def _change_quietly(self, model_id: str, note_id: str, values: dict[str, Any]) -> None:
        """Change a note if it still exists."""
        with self._lock:
            notes = self.all(model_id)
            for note in notes:
                if note["id"] == note_id:
                    note.update(values, updated=now())
            write_json(self._file(model_id), notes)

    def add(self, model_id: str, values: dict[str, Any]) -> dict[str, Any]:
        """Write a new note on a clip of one version, or on the model itself when it names no clip."""
        clips = self._library.info(model_id, values["version"])["clips"]
        if values["clip"] is None and (values["frame_start"], values["frame_end"]) != (None, None):
            raise ForgeError("A note on the model has no frames.")
        if values["clip"] is not None and values["clip"] not in [clip["name"] for clip in clips]:
            raise ForgeError(f"Version {values['version']} has no clip called {values['clip']}.")
        stamp = now()
        note = {"id": new_id(), **values, "status": "open", "last_result": None, "replies": [], "created": stamp, "updated": stamp}
        if note["frame_end"] is None:
            note["frame_end"] = note["frame_start"]
        self._check(note)
        with self._lock:
            write_json(self._file(model_id), [*self.all(model_id), note])
        return note

    def change(self, model_id: str, note_id: str, values: dict[str, Any]) -> dict[str, Any]:
        """Change some parts of a note."""
        with self._lock:
            notes = self.all(model_id)
            note = self._find(notes, note_id)
            note.update(values)
            self._check(note)
            note["updated"] = now()
            write_json(self._file(model_id), notes)
        return note

    def remove(self, model_id: str, note_id: str) -> None:
        """Delete a note."""
        with self._lock:
            notes = self.all(model_id)
            notes.remove(self._find(notes, note_id))
            write_json(self._file(model_id), notes)

    def _find(self, notes: list[dict[str, Any]], note_id: str) -> dict[str, Any]:
        """The note with this id."""
        for note in notes:
            if note["id"] == note_id:
                return note
        raise ForgeError("There is no such note.", 404)

    def _check(self, note: dict[str, Any]) -> None:
        """Refuse a note without words, with an unknown status or with its frames the wrong way round."""
        if not note["text"] or not note["text"].strip():
            raise ForgeError("Write something in the note.")
        if note["status"] not in STATUSES:
            raise ForgeError("A note is open, in_work or done.")
        start, end = note["frame_start"], note["frame_end"]
        if start is None and end is not None:
            raise ForgeError("A note with a last frame needs a first frame.")
        if start is not None and end is not None and end < start:
            raise ForgeError("The note's last frame is before its first.")
