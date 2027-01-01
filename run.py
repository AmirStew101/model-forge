"""Model Forge, from the console: python run.py --help lists everything it can do."""
from __future__ import annotations

import sys

LOWEST_PYTHON = (3, 11)
if sys.version_info < LOWEST_PYTHON:
    sys.exit("Model Forge needs Python %d.%d or newer, and this is %s. Install it from python.org." % (*LOWEST_PYTHON, sys.version.split()[0]))

import argparse
import json
import os
import socket
import subprocess
import threading
import time
import traceback
import venv
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / "Scripts" / "python.exe"
LOGS = Path(os.environ.get("MODEL_FORGE_LOGS") or ROOT / "logs")
LOG_KEPT_SECONDS = 7 * 24 * 3600
# The desktop app ends this long after its last window closed; a reload is back well inside it.
SECONDS_WITHOUT_WINDOW = 20
# How long Ctrl+C or the end of the app waits for open connections, such as a window's stream.
CLOSING_SECONDS = 3
# The exit code by which the app asks the run.py that started it to start it again, and the mark that there is one.
START_AGAIN = 75
HAS_STARTER = "MODEL_FORGE_HAS_STARTER"
RESTART_SECONDS = 60
MARKS = {"ok": "ok      ", "missing": "MISSING ", "optional": "optional"}


def read_arguments() -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Start Model Forge, or set it up. Without an option it starts in its own window.")
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    parser.add_argument("--version", action="version", version=f"Model Forge {version}", help="show the app's version")
    parser.add_argument("--setup", action="store_true", help="install what the app needs into .venv, then show the check")
    parser.add_argument("--shortcut", action="store_true", help="make a Desktop shortcut; alone or with --setup")
    parser.add_argument("--check", action="store_true", help="show what the app needs and what of it is there; exit code 0 when it can run")
    parser.add_argument("--json", action="store_true", help="with --check, --settings or --status: answer in JSON")
    parser.add_argument("--settings", action="store_true", help="show the settings")
    parser.add_argument("--set", nargs="+", metavar="NAME=VALUE", help="change settings; an empty value goes back to the default")
    parser.add_argument("--status", action="store_true", help="show whether this copy is running, and where")
    parser.add_argument("--stop", action="store_true", help="end this copy; a job that is running is finished first")
    parser.add_argument("--restart", action="store_true", help="have this copy start itself again, for example after its files were replaced")
    parser.add_argument("--selftest", action="store_true", help="prove that everything works, on a temporary library")
    parser.add_argument("--with-ai", action="store_true", help="with --selftest: also send one note to the AI")
    parser.add_argument("--pack", action="store_true", help="write a copy of the app to give away, in dist")
    parser.add_argument("--app", action="store_true", help="run as the desktop app: no console, and end with the window")
    parser.add_argument("--no-window", action="store_true", help="start only the server")
    parser.add_argument("--port", type=int, help="use this port; without it the app uses the one it used last, or the next free one")
    return parser.parse_args()


def set_up(wants_shortcut: bool, port: int | None) -> int:
    """Create .venv, install requirements.txt into it and show the check. Fails only when the app cannot start."""
    if not VENV_PYTHON.is_file():
        print(f"Creating {VENV}")
        venv.create(VENV, with_pip=True)
    print("Installing the packages")
    command = [str(VENV_PYTHON), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "-r", str(ROOT / "requirements.txt")]
    if subprocess.call(command):
        print("Setup failed: the packages could not be installed. The lines above say why.")
        return 1
    if wants_shortcut:
        add_shortcut()
    print()
    is_ready = show_check(False, port) == 0
    print()
    print("Setup is done. Two ways to start the app:")
    print(f"  {describe_start()}: opens the app in its own window, and ends when that window is closed.")
    print("  python run.py: the same window, but the app runs in this console until Ctrl+C.")
    if not is_ready:
        print("It starts, but part of it is off until what is marked MISSING above is there.")
    return 0


def describe_start() -> str:
    """What to double-click for this copy: its shortcut, when the Desktop has one, and its program."""
    from backend.setup_checks import shortcut_name

    program = f"Model Forge.exe in {ROOT}"
    name = shortcut_name()
    return f'"{name}" on the Desktop, or {program}' if name else program


def add_shortcut() -> int:
    """Make the Desktop shortcut and say what it is called."""
    from backend.common import ForgeError
    from backend.setup_checks import make_shortcut

    try:
        print(f'The Desktop shortcut to this copy is "{make_shortcut()}".')
    except ForgeError as error:
        print(f"No Desktop shortcut: {error.message}")
        return 1
    return 0


def show_check(as_json: bool, port: int | None) -> int:
    """Print every requirement with its state and how to fix it; 0 when nothing essential is missing."""
    from backend.settings import Settings
    from backend.setup_checks import check_port, is_ready, run_checks

    checks = [*run_checks(Settings()), check_port(port)]
    ready = is_ready(checks)
    if as_json:
        print(json.dumps({"ready": ready, "checks": checks}, indent=1))
        return 0 if ready else 1
    for check in checks:
        print(f"{MARKS[check['state']]}  {check['title']}: {check['detail']}")
        if check["state"] != "ok":
            print(f"            To fix it: {describe_fix(check['fix'])}")
        for notice in check.get("notices", []):
            print(f"            Tell the user: {notice}")
    print("Ready." if ready else "Not ready: something essential is missing.")
    return 0 if ready else 1


def describe_fix(fix: dict[str, str]) -> str:
    """A fix in words for the console, with the command when there is one."""
    if fix["kind"] == "setting":
        return f"{fix['text']} (python run.py --set {fix['setting']}=...)"
    if fix["kind"] == "action":
        return f"{fix['text']} (python run.py --shortcut)"
    return fix["text"]


def show_settings(as_json: bool) -> int:
    """Print every setting, where it came from, and whether its path is there."""
    from backend.settings import Settings

    values = Settings().described()
    if as_json:
        print(json.dumps(values, indent=1))
        return 0
    for name, found_name in ((name, name in values["found"]) for name in values if name not in ("found", "choices", "off", "own", "providers", "app_folder")):
        value = values[name]
        shown = "not set" if value == "" else {True: "on", False: "off"}.get(value, value) if isinstance(value, bool) else value
        origin = "set by you" if name in values["own"] else "default"
        missing = ", not there" if found_name and value and not values["found"][name] else ""
        print(f"{name} = {shown}   ({origin}{missing})")
    return 0


def change_settings(pairs: list[str]) -> int:
    """Change settings given as name=value, in the running app when there is one."""
    from backend.common import ForgeError
    from backend.instance import ask, find_running
    from backend.settings import Settings

    values: dict[str, Any] = {}
    for pair in pairs:
        name, equals, value = pair.partition("=")
        if not equals:
            print(f"Write it as name=value: {pair}")
            return 1
        values[name.strip()] = value
    try:
        running = find_running()
        if running is not None:
            # The running app keeps its own copy of the settings.
            ask(running["port"], "/settings", values, "PUT", 30)
        else:
            Settings().update(values)
    except ForgeError as error:
        print(error.message)
        return 1
    print(f"Changed {', '.join(values)}.")
    return 0


def show_status(as_json: bool) -> int:
    """Print whether this copy is running and what it does; 0 when it is running."""
    from backend.instance import find_running, is_locked

    running = find_running()
    if as_json:
        print(json.dumps({"running": running is not None, **(running or {})}, indent=1))
    elif running is None:
        print("Model Forge is starting or ending." if is_locked() else "Model Forge is not running.")
    elif running["is_old"]:
        print(f"Running on port {running['port']}, from before the last update. Close its window and start it again.")
    else:
        describe_running(running)
    return 0 if running else 1


def describe_running(running: dict[str, Any]) -> None:
    """Print the running app's state, a line for each part."""
    print(f"Running on port {running['port']}: http://127.0.0.1:{running['port']}")
    print(f"Windows connected: {running['windows']}")
    job = running["job"]
    print(f"Job: {job['title']}, and {running['waiting']} waiting" if job else "Job: none")
    print(f"Log: {running['log'] or 'in the console it was started from'}")
    print("Ends when: its window is closed" if running["ends_with_window"] else "Ends when: Ctrl+C, or --stop")
    if running["stopping"]:
        print("It was asked to stop, and ends when its jobs are done.")


def stop_app() -> int:
    """Ask this copy to end, and wait until it has."""
    from backend.instance import ask, find_running, is_locked

    running = find_running()
    if running is None and not is_locked():
        print("Model Forge is not running.")
        return 0
    if running is not None and running["is_old"]:
        print("The running app is from before the last update and cannot be stopped from here. Close its window.")
        return 1
    if running is not None:
        if running["job"]:
            print(f"Waiting for its job to finish: {running['job']['title']}", flush=True)
        ask(running["port"], "/stop", {}, "POST")
    while is_locked():
        time.sleep(0.3)
    print("Model Forge has ended. Its window closes by itself; one that stays open can be closed.")
    return 0


def restart_app() -> int:
    """Have this copy start itself again, after a job that is still running, and wait until it answers."""
    from backend.common import ForgeError
    from backend.instance import ask, find_running

    running = find_running()
    if running is None:
        print("Model Forge is not running. Its next start uses the files as they are now.")
        return 0
    try:
        if running["is_old"]:
            raise ForgeError("There is no restart in this version.", 404)
        if running["job"]:
            print(f"Waiting for its job to finish: {running['job']['title']}", flush=True)
        ask(running["port"], "/restart", {"wait": True}, "POST")
    except ForgeError:
        print("The running app is from before it could restart itself. Close its window and start it again.")
        return 1
    last_seen = time.monotonic()
    while time.monotonic() - last_seen < RESTART_SECONDS:
        time.sleep(0.5)
        now = find_running()
        if now is not None and now["pid"] != running["pid"]:
            print(f"Model Forge has started again, on port {now['port']}.")
            return 0
        if now is not None:
            last_seen = time.monotonic()
    print("Model Forge ended but did not start again. Start it, and look at the newest logs\\app_*.log.")
    return 1


def run_in_venv() -> int:
    """Run this same command with the Python in .venv, again each time the app asks for it."""
    if not VENV_PYTHON.is_file():
        print("The app is not set up yet. Run: python run.py --setup")
        return 1
    command = [str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]]
    try:
        while (code := subprocess.call(command, env={**os.environ, HAS_STARTER: "1"})) == START_AGAIN:
            pass
    except KeyboardInterrupt:
        return 0
    return code


def start_again() -> None:
    """Start the desktop app anew by itself, when no other run.py waits to do it."""
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def opens_maximized() -> bool:
    """Whether the app's window is opened filling the screen, as the settings say."""
    from backend.settings import Settings

    return Settings().open_maximized()


def write_to_log() -> Path:
    """Send everything this program prints to today's log, and drop logs older than a week."""
    LOGS.mkdir(parents=True, exist_ok=True)
    for old in LOGS.glob("app_*.log"):
        if time.time() - old.stat().st_mtime > LOG_KEPT_SECONDS:
            old.unlink(missing_ok=True)
    log = LOGS / f"app_{time.strftime('%Y-%m-%d')}.log"
    sys.stdout = sys.stderr = log.open("a", encoding="utf-8", buffering=1)
    return log


def note(message: str) -> None:
    """Write a line with the time."""
    print(f"{time.strftime('%H:%M:%S')} {message}", flush=True)


def start(forced_port: int | None, window: bool, is_app: bool, has_starter: bool) -> int:
    """Start the app, or show the window of this copy when it is running already.

    As the desktop app it writes to a log, shows its problems in a message box and ends with its window.
    """
    from backend.app_window import say, show_window
    from backend.common import ForgeError
    from backend.instance import choose_port, claim, record_end, record_start, record_window, take_restart

    log = write_to_log() if is_app else None
    try:
        running = claim()
        if running is not None:
            note(f"Model Forge is already running, on port {running['port']}.")
            if window:
                show_window(running["port"], running.get("window"), opens_maximized())
            return 0
        restarted = take_restart()
        taken, remark = choose_port(forced_port)
        if remark:
            note(remark)
        record_start(taken.getsockname()[1], log, is_app)
        if restarted and restarted["window"]:
            record_window(restarted["window"])
        try:
            wants_restart = serve(taken, window and not restarted, is_app, bool(restarted and restarted["has_windows"]))
        finally:
            record_end()
        if wants_restart and has_starter:
            return START_AGAIN
        if wants_restart:
            start_again()
    except ForgeError as error:
        note(error.message)
        if is_app:
            say(error.message)
        return 1
    except Exception:
        traceback.print_exc()
        if is_app:
            say(f"Model Forge could not start. What went wrong is in:\n{log}")
        return 1
    return 0


def serve(taken: socket.socket, window: bool, is_app: bool, expects_windows: bool) -> bool:
    """Run the server on a port until it is asked to end or, as the desktop app, its window has closed.

    `expects_windows` is for a restart: windows that were open come back. Returns whether to start again.
    """
    import uvicorn

    from backend import server as app
    from backend.app_window import open_window_when_ready
    from backend.instance import record_restart

    port = taken.getsockname()[1]
    # Uvicorn's own log settings color a console, which the desktop app does not have.
    config = uvicorn.Config(app.app, log_level="warning", use_colors=False, timeout_graceful_shutdown=CLOSING_SECONDS)
    server = uvicorn.Server(config)

    def watch() -> None:
        """Look every second whether the app is still wanted; a job that is running or waiting is finished first."""
        is_waiting = False
        while not server.should_exit:
            time.sleep(1)
            is_window_gone = is_app and app.windows.gone_for() >= SECONDS_WITHOUT_WINDOW
            if app.stop_wanted.is_set():
                reason = "Asked to stop."
            elif app.restart_wanted.is_set():
                reason = "Asked to restart."
            elif is_window_gone:
                reason = "The window is closed."
            else:
                is_waiting = False
                continue
            if not app.jobs.is_busy():
                note(f"{reason} Ending.")
                if app.restart_wanted.is_set() and not app.stop_wanted.is_set():
                    record_restart(app.windows.count() > 0)
                app.windows.end(app.stop_wanted.is_set())
                server.should_exit = True
            elif not is_waiting:
                note(f"{reason} A job is not finished. Waiting for it.")
                is_waiting = True

    if expects_windows:
        app.windows.expect()
    threading.Thread(target=watch, daemon=True).start()
    if window:
        threading.Thread(target=open_window_when_ready, args=(port, opens_maximized()), daemon=True).start()
    note(f"Started on port {port}: http://127.0.0.1:{port}{'' if is_app else ' (Ctrl+C stops it)'}")
    try:
        server.run(sockets=[taken])
    except KeyboardInterrupt:
        note("Ended.")
        return False
    note("Ended.")
    return app.restart_wanted.is_set() and not app.stop_wanted.is_set()


def do_task(arguments: argparse.Namespace) -> int | None:
    """Do what does not need the app's packages; None when nothing of that kind was asked for."""
    if arguments.setup:
        return set_up(arguments.shortcut, arguments.port)
    if arguments.shortcut:
        return add_shortcut()
    if arguments.check:
        return show_check(arguments.json, arguments.port)
    if arguments.settings:
        return show_settings(arguments.json)
    if arguments.set:
        return change_settings(arguments.set)
    if arguments.status:
        return show_status(arguments.json)
    if arguments.stop:
        return stop_app()
    if arguments.restart:
        return restart_app()
    return None


def main() -> int:
    """Do the task that was asked for, or start the app with the Python in .venv."""
    if sys.stdout is not None and not sys.stdout.isatty():
        # A program that reads the answer gets the same letters whatever the PC's language is.
        sys.stdout.reconfigure(encoding="utf-8")
    arguments = read_arguments()
    done = do_task(arguments)
    if done is not None:
        return done
    has_starter = os.environ.pop(HAS_STARTER, None) is not None
    is_desktop_start = arguments.app and Path(sys.executable).name.lower() == "pythonw.exe"
    if Path(sys.prefix).resolve() != VENV.resolve() or not (has_starter or is_desktop_start or arguments.pack or arguments.selftest):
        return run_in_venv()
    os.chdir(ROOT)
    if arguments.pack:
        from backend.pack import pack

        return pack()
    if arguments.selftest:
        from backend.selftest import run_selftest

        return run_selftest(arguments.with_ai)
    return start(arguments.port, not arguments.no_window, arguments.app, has_starter)


if __name__ == "__main__":
    sys.exit(main())
