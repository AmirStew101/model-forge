"""This copy of the app as it runs: only once for each library, on a port of its own. Standard library only.

Files in the library's folder: `running.lock` is held for as long as the app runs, `running.json` says where it
runs, and `port.json` holds the port it used last. `restart.json`
is there only while it starts itself again.
"""
import json
import msvcrt
import os
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO

from backend.common import ROOT, WORKSPACE, ForgeError, now, read_json, write_json

HOST = "127.0.0.1"
USUAL_PORT = 8787
PORTS_TRIED = 100
LOCK_FILE = WORKSPACE / "running.lock"
RUNNING_FILE = WORKSPACE / "running.json"
PORT_FILE = WORKSPACE / "port.json"
RESTART_FILE = WORKSPACE / "restart.json"
# How long a start waits for a copy that is just starting or ending.
CLAIM_SECONDS = 30
# A note of a restart that is older than this is from one that did not come back.
RESTART_SECONDS = 60
# Kept open until this program ends, because closing it gives the lock back.
_held: list[BinaryIO] = []


def ask(port: int, address: str, body: dict[str, Any] | None = None, method: str = "GET", seconds: float = 10) -> Any:
    """Send a request to a Model Forge on this PC; a refusal is a ForgeError, no answer an OSError."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://{HOST}:{port}/api{address}", data, {"Content-Type": "application/json"}, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=seconds) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        try:
            message = json.load(error)["error"]
        except (ValueError, KeyError, TypeError):
            message = f"The answer was {error.code}."
        raise ForgeError(message, error.code) from error


# One start at a time ----------------------------------------------------------------------------

def take_lock() -> bool:
    """Take the lock for as long as this program lives; False when another program has it."""
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    stream = LOCK_FILE.open("a+b")
    try:
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        stream.close()
        return False
    _held.append(stream)
    return True


def is_locked() -> bool:
    """Whether this copy is running, starting or ending."""
    if not LOCK_FILE.is_file():
        return False
    if not take_lock():
        return True
    _held.pop().close()
    return False


def claim() -> dict[str, Any] | None:
    """Become the one running app of this copy. Returns None when that worked, else the one that runs already."""
    deadline = time.monotonic() + CLAIM_SECONDS
    while time.monotonic() < deadline:
        old = find_old_version()
        if old is not None:
            return old
        if take_lock():
            return None
        running = find_running()
        if running is not None and not running["stopping"]:
            return running
        time.sleep(0.3)
    raise ForgeError("Model Forge is still ending, or finishing a job. Try again in a while.")


# The running app --------------------------------------------------------------------------------

def find_running() -> dict[str, Any] | None:
    """What `running.json` and the running app itself say about it; None when it does not answer."""
    if not is_locked():
        return find_old_version()
    record = read_json(RUNNING_FILE, {})
    try:
        state = ask(record["port"], "/status")
        is_it = state["pid"] == record["pid"]
    except (ForgeError, OSError, ValueError, KeyError, TypeError):
        return None
    return {**record, **state, "is_old": False} if is_it else None


def find_old_version() -> dict[str, Any] | None:
    """This copy running from before an update, when it did not take a lock; two at once would share a library."""
    if WORKSPACE != ROOT / "workspace" or is_locked():
        return None
    port = last_port()
    if can_use(port) or folder_of_running(port) != ROOT:
        return None
    return {"port": port, "is_old": True, "stopping": False}


def record_start(port: int, log: Path | None, ends_with_window: bool) -> None:
    """Write down where this program runs, for the next start and for the console."""
    write_json(PORT_FILE, {"port": port})
    write_json(RUNNING_FILE, {
        "port": port,
        "pid": os.getpid(),
        "started": now(),
        "log": str(log) if log else None,
        "ends_with_window": ends_with_window,
        "window": None,
    })


def record_restart(has_windows: bool) -> None:
    """Leave the next start what it needs to go on as this one."""
    window = read_json(RUNNING_FILE, {}).get("window")
    write_json(RESTART_FILE, {"at": time.time(), "window": window, "has_windows": has_windows})


def take_restart() -> dict[str, Any] | None:
    """What a restart left for this start, or None when this is an ordinary one."""
    left = read_json(RESTART_FILE)
    RESTART_FILE.unlink(missing_ok=True)
    return left if left and time.time() - left["at"] < RESTART_SECONDS else None


def record_window(window: int) -> None:
    """Write down which window on the screen is this copy's."""
    record = read_json(RUNNING_FILE, {})
    if record:
        write_json(RUNNING_FILE, {**record, "window": window})


def record_end() -> None:
    """Take the record away."""
    RUNNING_FILE.unlink(missing_ok=True)


# The port ---------------------------------------------------------------------------------------

def last_port() -> int:
    """The port this copy used last."""
    return read_json(PORT_FILE, {}).get("port", USUAL_PORT)


def bind(port: int) -> socket.socket | None:
    """Take a port, or None when something else has it."""
    taken = socket.socket()
    try:
        taken.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        taken.bind((HOST, port))
    except (OSError, OverflowError):
        taken.close()
        return None
    return taken


def can_use(port: int) -> bool:
    """Whether a port is free."""
    taken = bind(port)
    if taken is None:
        return False
    taken.close()
    return True


def choose_port(forced: int | None) -> tuple[socket.socket, str]:
    """Take the forced port, else the one used last, else the next free one. Returns it, and a remark when it moved."""
    wanted = forced if forced is not None else last_port()
    taken = bind(wanted)
    if taken is not None:
        return taken, ""
    user = describe_user(wanted)
    if forced is not None:
        raise ForgeError(f"Port {wanted} is in use by {user}. Leave out --port, or give another.")
    for port in range(wanted + 1, min(wanted + PORTS_TRIED, 65536)):
        taken = bind(port)
        if taken is not None:
            return taken, f"Port {wanted} is in use by {user}; this copy uses {port}."
    raise ForgeError(f"Port {wanted} is in use by {user}, and no port near it is free. Give one with --port.")


def describe_user(port: int) -> str:
    """What uses a port that this copy cannot have."""
    return "another copy" if folder_of_running(port) else "another program"


def folder_of_running(port: int) -> Path | None:
    """The folder of the Model Forge on a port, whichever version or copy, or None when it is another program."""
    try:
        values = ask(port, "/settings")
        if "app_folder" in values:
            return Path(values["app_folder"])
        # A version from before that field: its own Python is in the .venv of its folder.
        return Path(values["python_numpy"]).parents[2] if "checker_dir" in values else None
    except (ForgeError, OSError, ValueError, KeyError, TypeError, IndexError):
        return None
