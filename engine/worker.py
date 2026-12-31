"""The hidden Blender: listens on this PC only and runs one command at a time.

Start it with: blender.exe --background --factory-startup --python engine/worker.py -- --port N
"""

import argparse
import json
import socket
import sys
import traceback
from pathlib import Path
from typing import Any, BinaryIO

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import actions, export, session, view  # noqa: E402,F401  Importing a module registers its commands.
from engine.registry import CommandError, command, run_command  # noqa: E402

# How long a worker started with --once waits for its client before it gives up, in seconds.
FIRST_CLIENT_SECONDS = 300


class Quit(Exception):
    """Raised by the quit command to end the worker once it has been answered."""


@command("quit")
def quit_worker() -> None:
    """End the worker. Unsaved changes are dropped."""
    raise Quit


def plain_error(error: Exception) -> str:
    """Return an error as one sentence. Anything unexpected is also written in full to the log."""
    if isinstance(error, CommandError):
        return str(error)
    traceback.print_exc()
    text = str(error).strip().removeprefix("Error: ").replace("\n", " ")
    return f"Blender could not do this: {text or type(error).__name__}"


def answer(request: Any) -> tuple[dict[str, Any], bool]:
    """Run one request. Returns the answer and whether the worker goes on."""
    if not isinstance(request, dict):
        return {"id": None, "ok": False, "error": "A request must be an object."}, True
    number = request.get("id")
    try:
        result = run_command(request.get("cmd"), request.get("args", {}))
        json.dumps(result, allow_nan=False)
    except Quit:
        return {"id": number, "ok": True, "result": None}, False
    except Exception as error:
        return {"id": number, "ok": False, "error": plain_error(error)}, True
    return {"id": number, "ok": True, "result": result}, True


def serve_client(stream: BinaryIO) -> tuple[bool, bool]:
    """Answer one client until it leaves. Returns whether the worker goes on and whether a real request came.

    A line that is not JSON ends the connection, so that a web page posting to this port cannot run commands.
    """
    spoke = False
    for line in stream:
        try:
            request = json.loads(line)
        except ValueError:
            stream.write(b'{"id": null, "ok": false, "error": "The request is not JSON."}\n')
            stream.flush()
            return True, spoke
        spoke = True
        reply, goes_on = answer(request)
        stream.write(json.dumps(reply).encode() + b"\n")
        stream.flush()
        sys.stdout.flush()
        if not goes_on:
            return False, spoke
    return True, spoke


def serve(port: int, once: bool) -> None:
    """Listen until told to quit, or until the first client leaves when `once` is set."""
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen(1)
        if once:
            listener.settimeout(FIRST_CLIENT_SECONDS)
        print(f"Engine ready on port {port}.", flush=True)
        goes_on = True
        while goes_on:
            try:
                connection, _address = listener.accept()
            except TimeoutError:
                print("No client came.", flush=True)
                return
            connection.settimeout(None)
            spoke = False
            try:
                with connection, connection.makefile("rwb") as stream:
                    goes_on, spoke = serve_client(stream)
            except OSError as error:
                print(f"The client was lost: {error}", flush=True)
                spoke = True
            if once and spoke:
                return


def main() -> None:
    """Read the options after `--` and serve."""
    parser = argparse.ArgumentParser(prog="worker.py")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--once", action="store_true", help="end when the first client leaves")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    session.start_session()
    serve(options.port, options.once)


if __name__ == "__main__":
    main()
