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
# What an AI that its program's own rules keep in the work folder calls a job's two programs in its shell. Claude Code
# takes a rule with a wildcard only for a command that starts with a plain name: `& "a path" ...` is refused whatever the
# rule says. So the folders of the two programs go first on the PATH, and the rules and the brief use these names.
PYTHON_NAME, BLENDER_NAME = "python", "blender"
# Said in the brief to such an AI: what its rules allow, and then what a refused command means for its program.
NAMED_RULES = (
    "Rules of the program you run in: its file tools read, search and write files in this folder. Its shell runs only "
    f"commands that start with `{PYTHON_NAME}` or `{BLENDER_NAME}`: for this job those two names are the Python and the "
    "Blender below."
)
# For a program that goes on after a refusal. Without this, an AI whose first command of another kind is refused takes
# its shell for switched off and gives up.
TOLD_RULES = (
    f"{NAMED_RULES} A command that starts with `&` or with a path is refused, and so is any other shell command. Such a "
    "refusal can read as if the whole shell were refused: it is only that one command, and the two names still run. So a "
    "refused command is no reason to stop: read and search with the file tools, and run Python and Blender by those names."
)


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
    # What to say in place of the first prompt, when a run that ended at a refused action is taken up again.
    reminder: str = ""
    # Whether the user let the program trust the work folder, for one that asks.
    trust_folder: bool = False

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
    not_signed_in = ""
    # Whether a job was really done with it on Windows while this was built; the reason when it was not.
    not_proven = ""
    level = OPEN
    # Why it is on that level.
    containment = ""
    # What its rules allow, said to the AI in the brief; nothing for a program that needs no telling. With it, the brief
    # calls the job's programs by PYTHON_NAME and BLENDER_NAME, which the job's PATH leads to.
    brief_rules = ""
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
    # Setting it up from inside the app, once it is installed.
    # The words of its own sign-in command, or None when it has none, and what to do in the window it opens.
    sign_in_words: tuple[str, ...] | None = None
    sign_in_help = ""
    # The variable that lets it trust the folder it runs in, for a program that works only in a trusted one.
    trust_variable = ""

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
        if self.trust_variable and task.trust_folder:
            kept[self.trust_variable] = "true"
        if self.brief_rules:
            # Its brief calls the job's programs by their plain names.
            folders = dict.fromkeys(str(Path(tool).parent) for tool in task.tools)
            kept["PATH"] = os.pathsep.join([*folders, kept.get("PATH", "")])
        return kept

    def own_environment(self) -> dict[str, str]:
        """The variables its own windows run with, such as its sign-in: the user's."""
        return dict(os.environ)

    def read(self, task: Task) -> Outcome:
        """What a run left, from its output and its last message."""
        raise NotImplementedError

    def stopped_because(self, code: int, folder: Path) -> str | None:
        """Why its run in a model's work folder ended with a code of its own, said with what the user does about it; None for the rest."""
        return None

    def after_refusal(self, outcome: Outcome) -> str | None:
        """What to tell a program whose run ended at a refused action, so that it goes on; None for one that goes on by itself."""
        return None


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
