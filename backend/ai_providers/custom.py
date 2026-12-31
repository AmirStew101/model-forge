"""Any program the user names, by a command line of their own."""
import ctypes
import os
import shutil
from pathlib import Path

from backend.ai_providers.base import OPEN, Outcome, Provider, Task, last_words

PLACES = ("{brief}", "{folder}", "{model}")


class CustomCommand(Provider):
    """The user's own command. It gets the brief as a file and on its standard input."""

    id = "custom"
    name = "Custom command"
    install = "Give the command line of any agent program that can run commands and write files in a folder."
    level = OPEN
    containment = "The app cannot keep your own command inside the AI work folder: it can write anywhere you can, unless it limits itself."
    company = "wherever your command sends them,"
    account = "whatever account it uses"
    adds = "Your command runs with your own environment variables, and adds whatever instruction files and settings it reads."
    can_continue = False
    has_program = False
    has_effort = False
    has_command = True

    def find(self) -> str | None:
        """There is nothing to look for: the user gives the command."""
        return None

    def command(self, task: Task) -> list[str]:
        """The user's command line with its places filled in, each inside the word it stands in."""
        values = dict(zip(PLACES, (str(task.brief), str(task.job), task.model)))
        words = []
        for word in split_words(task.command):
            for place, value in values.items():
                word = word.replace(place, value)
            words.append(word)
        return [program_of(task.command) or words[0], *words[1:]]

    def environment(self, task: Task) -> dict[str, str]:
        """The user's own, because only they know what their program needs."""
        return {**os.environ, "TEMP": str(task.workspace / "temp"), "TMP": str(task.workspace / "temp")}

    def read(self, task: Task) -> Outcome:
        """The end of its output; it has no conversation to go on with."""
        return Outcome(None, last_words(task.log))


def split_words(line: str) -> list[str]:
    """Split a command line as Windows does."""
    if not line.strip():
        return []
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes, split.restype = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)], ctypes.POINTER(ctypes.c_wchar_p)
    count = ctypes.c_int()
    words = split(line.strip(), ctypes.byref(count))
    try:
        return [words[place] for place in range(count.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(words)


def program_of(line: str) -> str | None:
    """The full path of the program a command line starts, or None when it is not there."""
    words = split_words(line)
    return shutil.which(words[0]) if words else None
