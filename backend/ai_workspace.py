"""The folder the AI works in: it holds only what a job needs and, unless the user chose otherwise, nothing personal."""
import os
import shutil
import stat
import sys
import time
from collections.abc import Callable
from pathlib import Path
from string import Template
from typing import Any

from backend.ai_providers.base import PYTHON_NAME
from backend.common import ROOT, ForgeError
from backend.privacy import ai_folder_problem, check_file, check_text

TEMPLATE = Path(__file__).with_name("brief_template.md")
MODEL_TEMPLATE = Path(__file__).with_name("model_brief_template.md")
MARK = ".model-forge"
KEPT_SECONDS = 7 * 24 * 3600
EARLIER_JOBS_NAMED = 5


def remove_folder(folder: Path) -> None:
    """Delete a folder, including the files in it that are marked read-only."""
    def allow(action: Callable[[str], Any], path: str, _error: Any) -> None:
        """Clear the mark and try again."""
        os.chmod(path, stat.S_IWRITE)
        action(path)

    if folder.exists():
        # The older name of this option goes away in a later Python.
        option = "onexc" if sys.version_info >= (3, 12) else "onerror"
        shutil.rmtree(folder, **{option: allow})


class AiWorkspace:
    """One model's folder for the AI."""

    def __init__(self, root: str, model_id: str, hide_name: bool) -> None:
        """Find the folder; nothing is made yet. `hide_name` keeps the user's name from the AI."""
        self.folder = Path(root) / model_id
        self.hide_name = hide_name

    def prepare(self, checker_script: Path | None, config: Path | None, events: Path | None) -> None:
        """Make the folder and bring its copies of the engine, the checker and the model's own files up to date."""
        problem = ai_folder_problem(str(self.folder)) if self.hide_name else None
        if problem:
            raise ForgeError(problem)
        if self.folder.is_dir() and any(self.folder.iterdir()) and not (self.folder / MARK).is_file():
            raise ForgeError(f"{self.folder} already holds something else. Choose another AI workspace in the settings.")
        (self.folder / "jobs").mkdir(parents=True, exist_ok=True)
        (self.folder / MARK).touch()
        self._copy_scripts(ROOT / "engine", "engine")
        if checker_script is not None:
            self._copy_scripts(checker_script.parent, "checker")
        for name in ("ref", "temp"):
            remove_folder(self.folder / name)
            (self.folder / name).mkdir()
        if config is not None:
            self._copy_checked(config, self.folder / "ref" / "limits.json", "model's checker config")
        if events is not None:
            self._copy_checked(events, self.folder / "ref" / "events.json", "model's events file")

    def new_job(self) -> Path:
        """Make the next job's folder."""
        numbers = [int(path.name) for path in (self.folder / "jobs").iterdir() if path.name.isdigit()]
        folder = self.folder / "jobs" / str(max(numbers, default=0) + 1)
        (folder / "out").mkdir(parents=True)
        return folder

    def name_earlier_jobs(self, job: Path) -> None:
        """Tell an AI that knows nothing of the earlier jobs on this model where they are."""
        done = [path for path in self.folder.glob("jobs/*") if path.name.isdigit() and int(path.name) < int(job.name)]
        done = sorted((path for path in done if (path / "out" / "REPORT.md").is_file()), key=lambda path: int(path.name))
        if done:
            names = ", ".join(f"`jobs\\{path.name}`" for path in done[-EARLIER_JOBS_NAMED:])
            with (job / "BRIEF.md").open("a", encoding="utf-8") as brief:
                brief.write(
                    f"\n## Earlier jobs on this model\n\nThey were done in another conversation, and are in {names}: each has"
                    " its `BRIEF.md` and its `out\\REPORT.md`. Not all of their results were kept.\n"
                )

    def check_models(self, job: Path) -> None:
        """Refuse the job when a model in it still holds the user's name."""
        for name in ("work.blend", "before.glb"):
            try:
                check_file(job / name, f"model ({name})", self.hide_name)
            except ForgeError:
                (job / name).unlink()
                raise

    def tidy(self) -> None:
        """Remove jobs older than a week, but keep the newest so that numbers are not used again."""
        jobs = self.folder / "jobs"
        if not (self.folder / MARK).is_file() or not jobs.is_dir():
            return
        folders = sorted((path for path in jobs.iterdir() if path.name.isdigit()), key=lambda path: int(path.name))
        for folder in folders[:-1]:
            if time.time() - folder.stat().st_mtime > KEPT_SECONDS:
                remove_folder(folder)

    def drop_large_files(self, job: str) -> None:
        """Remove the models from a finished job's folder and keep its brief and report."""
        if (self.folder / MARK).is_file() and job.isdigit():
            for pattern in ("*.blend", "*.glb"):
                for path in (self.folder / "jobs" / job).rglob(pattern):
                    path.unlink(missing_ok=True)

    def remove(self) -> None:
        """Remove the whole folder, when it is one this app made."""
        if (self.folder / MARK).is_file():
            remove_folder(self.folder)

    def _copy_scripts(self, source: Path, name: str) -> None:
        """Replace the AI's read-only copy of a folder of Python files."""
        target = self.folder / name
        remove_folder(target)
        target.mkdir()
        for path in source.glob("*.py"):
            self._copy_checked(path, target / path.name, f"file {name}\\{path.name}")
            (target / path.name).chmod(stat.S_IREAD)

    def _copy_checked(self, source: Path, target: Path, what: str) -> None:
        """Copy a file once it is known to hold nothing personal."""
        check_file(source, what, self.hide_name)
        shutil.copyfile(source, target)


def quoted(text: str) -> str:
    """The user's words as a quotation, line by line."""
    return "\n".join(f"> {line}".rstrip() for line in text.strip().splitlines())


def frame_text(note: dict[str, Any], fps: float) -> str:
    """Where a note was written, in frames and seconds."""
    start, end = note["frame_start"], note["frame_end"]
    if start is None:
        return "on the whole clip"
    if end is None or end == start:
        return f"at frame {start:g} ({start / fps:.2f} s)"
    return f"at frames {start:g} to {end:g} ({start / fps:.2f} to {end / fps:.2f} s)"


def write_brief(
    job: Path,
    note: dict[str, Any],
    clip: dict[str, Any],
    fps: float,
    programs: dict[str, str],
    has_checker: bool,
    has_events: bool,
    has_entry: bool,
    hide_name: bool,
    rules: str,
) -> Path:
    """Fill in the template for one note and return the brief's path. `rules` is what the AI's program allows, or nothing."""
    where = frame_text(note, fps)
    name = f"jobs\\{job.name}"
    scope = note["scope"]
    may_change = f"The clip `{note['clip']}`, on every bone and frame the note needs."
    if scope.get("bones"):
        may_change = f"The clip `{note['clip']}`, and in it only these bones: {', '.join(scope['bones'])}. The app puts back the others."
    elif scope.get("kind"):
        may_change = f"The clip `{note['clip']}`, and in it only what belongs to: {scope['kind']}."
    ref_lines = "- `ref\\events.json`: every clip's events, markers and hit frames.\n" if has_events else ""
    limits_line = checker_line = entry_line = ""
    run_python = shell_call(programs["python"], PYTHON_NAME, rules)
    if has_entry:
        ref_lines += f"- `{name}\\before_events_clip.json`: this clip's own entry in the events file.\n"
        entry_line = (
            f"- `events_clip.json`: only if the clip's length changed, or the frame of anything in"
            f" `{name}\\before_events_clip.json` moved (a hit window, a shot, a marker, a footfall, the last frame,"
            " the duration): that entry, corrected, in the same shape and with all its keys. Otherwise leave none.\n"
        )
    if has_checker:
        limits_line = "- The limits in `ref\\limits.json`, for the joints, the feet, the hands and what may touch what.\n"
        ref_lines += "- `ref\\limits.json`: this character's limits, which the checker measures.\n"
        events = " --events ref\\events.json" if has_events else ""
        checker_line = (
            f"- The checker, on your export: `{run_python} checker\\check_anims.py {name}\\out\\model.glb"
            f" --config ref\\limits.json{events} --clips {note['clip']} --jobs 1`\n"
            f"  Run it on `{name}\\before.glb` too: only what is new counts. An export without the other clips also gets"
            " faults for joins and for the jaw that say nothing about your work.\n"
        )
    text = Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        job=name,
        clip=note["clip"],
        where=where,
        where_result=where,
        note=quoted(note["text"]),
        replies=reply_text(note, job),
        may_change=may_change,
        last_frame=f"{clip['frames']:g}",
        fps=f"{fps:g}",
        limits_line=limits_line,
        ref_lines=ref_lines,
        checker_line=checker_line,
        entry_line=entry_line,
        rules_line=rules_line(rules),
        run_python=run_python,
        python=programs["python"],
        blender=programs["blender"],
    )
    return save_brief(job, text, hide_name)


def rules_line(rules: str) -> str:
    """What the AI's program allows, as a paragraph of the brief's commands; nothing when it has no such rules."""
    return f"\n{rules}\n" if rules else ""


def start_line(job: str, rules: str) -> str:
    """How to start a script of its own, for an AI kept by rules: its shell takes that one form, and it has to see it."""
    return f"\nStart such a script from this folder with `{PYTHON_NAME} {job}\\run.py`, under whatever name you gave it.\n" if rules else ""


def shell_call(program: str, name: str, rules: str) -> str:
    """How a brief writes a call of one of the job's programs: by its plain name for an AI kept by rules, else by its path."""
    return name if rules else f'& "{program}"'


def reply_text(note: dict[str, Any], job: Path) -> str:
    """What the user said about earlier attempts, and where the last one is."""
    if not note["replies"]:
        return ""
    words = "\n\n".join(quoted(reply["text"]) for reply in note["replies"])
    text = f"\nAn earlier attempt was looked at and not kept, with these words:\n\n{words}\n"
    text += "\nThe files below do not have that attempt: they are the current version."
    earlier = note["replies"][-1]["ai_job"]
    if (job.parent / earlier / "out" / "model.blend").is_file():
        text += f" It is in `jobs\\{earlier}\\out\\`."
    return text + "\n"


def save_brief(job: Path, text: str, hide_name: bool) -> Path:
    """Write the brief once it is known to hold nothing personal."""
    check_text(text, "note or its brief", hide_name)
    path = job / "BRIEF.md"
    path.write_text(text, encoding="utf-8")
    return path


def write_model_brief(
    job: Path,
    note: dict[str, Any],
    clips: list[str],
    fps: float,
    programs: dict[str, str],
    has_limits: bool,
    hide_name: bool,
    rules: str,
) -> Path:
    """Fill in the template for a note on the model itself and return the brief's path. `rules` is as for `write_brief`."""
    may_change = "The model: its meshes, and what the note names besides."
    if note["scope"].get("bones"):
        may_change = f"The model, and of it only what belongs to these parts: {', '.join(note['scope']['bones'])}."
    clips_line = ""
    if clips:
        clips_line = f"- Every clip ({len(clips)}, at {fps:g} frames a second), key for key. The app puts the clips back as they were.\n"
    text = Template(MODEL_TEMPLATE.read_text(encoding="utf-8")).substitute(
        job=f"jobs\\{job.name}",
        note=quoted(note["text"]),
        replies=reply_text(note, job),
        may_change=may_change,
        clips_line=clips_line,
        ref_lines="- `ref\\limits.json`: this character's joint limits.\n" if has_limits else "",
        rules_line=rules_line(rules),
        start_line=start_line(f"jobs\\{job.name}", rules),
        python=programs["python"],
        blender=programs["blender"],
    )
    return save_brief(job, text, hide_name)
