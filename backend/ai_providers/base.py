"""What the app needs to know about a program that can work as its AI, and what a run of it left. Standard library only."""
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ASK_SECONDS = 15
SECRET_NAMES = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)
PROMPT = "Do the work that this brief describes, and finish it in this run."
SAID_LENGTH = 400
# How well a program is kept inside the AI's work folder.
INSIDE, TOLD, OPEN = "inside", "told", "open"
CONTAINMENT_TITLES = {INSIDE: "Kept inside", TOLD: "Told to stay inside", OPEN: "Not kept inside"}


@dataclass
class Task:
    """One job for the AI."""

    program: str
    model: str
    effort: str
    # The user's own command line, for the custom command.
    command: str
    workspace: Path
    job: Path
    # What the program prints goes here, outside the work folder.
    log: Path
    # The conversation to go on with, or None to start one.
    session: str | None
    # The programs the brief tells the AI to run.
    tools: list[str]

    @property
    def brief(self) -> Path:
        """The file that says what to do."""
        return self.job / "BRIEF.md"

    @property
    def answer(self) -> Path:
        """Where a program that can do so leaves its last message."""
        return self.job / "answer.txt"

    @property
    def rules(self) -> Path:
        """Where the rules for a program are written: beside the log, so that the AI cannot change them."""
        return self.log.with_suffix(".rules")


@dataclass
class Outcome:
    """What a run left besides its files."""

    session: str | None = None
    said: str = ""
    # Set when the program reports a failure of its own, whatever its exit code.
    has_failed: bool = False
    # What its own permission rules refused.
    refused: list[str] = field(default_factory=list)


class Provider:
    """One program that can work as the AI. Each one is a class of its own, in a file of its own."""

    id = ""
    name = ""
    # What to install and do, for someone who does not have it.
    install = ""
    not_signed_in = ""
    # Whether a job was really done with it on Windows while this was built; the reason when it was not.
    not_proven = ""
    level = OPEN
    # Why it is on that level.
    containment = ""
    # Whom a note goes to, and through what.
    company = ""
    account = "your own account with it"
    # What the program adds to a job by itself, and anything else to know about that.
    adds = ""
    adds_more = ""
    can_continue = True
    has_program = True
    has_effort = True
    has_command = False
    # Names of variables that look like secrets but which the program signs in with.
    sign_in_variables: tuple[str, ...] = ()

    @property
    def sends(self) -> str:
        """Where a note goes, in a sentence."""
        return f"The model, your note, and the model's limits and events go to {self.company} through {self.account}."

    @property
    def notice(self) -> str:
        """What the user should know before the first note is sent, whole."""
        return (
            f"When you send a note to {self.name}, a copy of that model, your note, and the model's limits and events go to "
            f"{self.company} through {self.account}. {self.adds} Nothing else in Model Forge leaves your PC."
        )

    def find(self) -> str | None:
        """The program on this PC, or None."""
        raise NotImplementedError

    def is_signed_in(self, program: str) -> bool | None:
        """Whether it is signed in, by its own status command; None when it has none."""
        return None

    def choices(self, program: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """The models that can be chosen, the usual one first, and every effort they take."""
        return [], []

    def command(self, task: Task) -> list[str]:
        """The command line that does a task; the brief is on its standard input."""
        raise NotImplementedError

    def environment(self, task: Task) -> dict[str, str]:
        """The variables it runs with: none that look like a secret, and a temporary folder inside the work folder."""
        kept = {
            name: value for name, value in os.environ.items()
            if name in self.sign_in_variables or not SECRET_NAMES.search(name)
        }
        kept["TEMP"] = kept["TMP"] = str(task.workspace / "temp")
        return kept

    def read(self, task: Task) -> Outcome:
        """What a run left, from its output and its last message."""
        raise NotImplementedError


def ask(program: str, *words: str, environment: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    """Run one of a program's own commands and return its answer."""
    return subprocess.run(
        [program, *words],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=ASK_SECONDS, env=environment,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def says_yes(program: str, *words: str, environment: dict[str, str] | None = None) -> bool:
    """Whether a status command ends well. What it prints is neither kept nor shown."""
    try:
        return ask(program, *words, environment=environment).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def on_path(name: str, *places: Path) -> str | None:
    """A program on the PATH, or in one of its usual places."""
    found = shutil.which(name)
    if found:
        return found
    return next((str(place) for place in places if place.is_file()), None)


def read_events(log: Path) -> list[dict[str, Any]]:
    """The JSON objects in a log that has one to a line, between whatever else was printed."""
    events = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
    return events


def last_words(log: Path) -> str:
    """The end of a log, for a program that leaves no message."""
    return log.read_text(encoding="utf-8", errors="replace").strip()[-SAID_LENGTH:]


def simple_choices(values: dict[str, str]) -> list[dict[str, Any]]:
    """Choices from {value: label}."""
    return [{"value": value, "label": label} for value, label in values.items()]
