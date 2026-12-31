"""Starts the hidden Blender and sends it commands. Standard library only.

    with Engine(blend="model.blend") as engine:
        engine.call("retime", action="walk", anchors=[[0, 0], [12, 18], [31, 37]])
"""

import json
import os
import socket
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Self

from engine.find_blender import find_blender

ROOT = Path(__file__).resolve().parents[1]
LOGS = Path(os.environ.get("MODEL_FORGE_LOGS") or ROOT / "logs")


class EngineError(Exception):
    """A command that failed, or an engine that could not start or was lost. The text is a plain sentence."""


class EngineTimeout(EngineError):
    """A command that did not answer in time. The worker is still busy with it; stop the engine to end it."""


def free_port() -> int:
    """Return a port on this PC that nothing is using."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Engine:
    """One hidden Blender and the connection to it. Use one at a time, from one thread at a time."""

    def __init__(
        self,
        blend: str | Path | None = None,
        blender: str | Path | None = None,
        start_timeout: float = 120,
        call_timeout: float = 280,
    ) -> None:
        """Set up the engine without starting it. `blend` is opened by `start`; `blender` is found when it is not given. Timeouts are in seconds."""
        self.blend = blend
        found = blender or find_blender()
        self.blender = Path(found) if found else None
        self.start_timeout = start_timeout
        self.call_timeout = call_timeout
        # Where Blender's own output goes, set by `start`.
        self.log: Path | None = None
        self._process: subprocess.Popen[bytes] | None = None
        self._socket: socket.socket | None = None
        self._last_id = 0
        # The start of an answer that a timeout cut off, completed by the next read.
        self._partial = b""

    def __enter__(self) -> Self:
        """Start the engine for a with block."""
        self.start()
        return self

    def __exit__(self, *_error: object) -> None:
        """Stop the engine at the end of a with block."""
        self.stop()

    @property
    def running(self) -> bool:
        """Whether Blender is alive."""
        return self._process is not None and self._process.poll() is None

    def start(self) -> None:
        """Start Blender, wait until it answers and open the file given to the constructor."""
        if self.running:
            raise EngineError("The engine is already running.")
        port = free_port()
        self._launch(port)
        try:
            self._connect(port)
            self.call("state", timeout=self.start_timeout)
            if self.blend is not None:
                self.call("open", blend=str(Path(self.blend).absolute()))
        except BaseException:
            self.stop()
            raise

    def call(self, cmd: str, *, timeout: float | None = None, **args: Any) -> Any:
        """Run a command and return its result. Raises EngineError with the reason when it fails."""
        if self._socket is None:
            raise EngineError("The engine is not running.")
        self._last_id += 1
        request = {"id": self._last_id, "cmd": cmd, "args": args}
        limit = self.call_timeout if timeout is None else timeout
        line = json.dumps(request).encode() + b"\n"
        try:
            self._socket.settimeout(limit)
            self._socket.sendall(line)
            reply = self._read_reply(time.monotonic() + limit)
        except TimeoutError as error:
            raise EngineTimeout(f"The command {cmd} did not answer within {limit:g} seconds.") from error
        except OSError as error:
            raise EngineError(f"Blender stopped during {cmd}. See {self.log}") from error
        if not reply["ok"]:
            raise EngineError(reply["error"])
        return reply["result"]

    def stop(self) -> None:
        """End Blender. One that is busy or does not end by itself is ended by force."""
        if self._socket is not None:
            try:
                self.call("quit", timeout=5)
            except EngineError:
                pass
            self._socket.close()
            self._socket = None
        if self._process is not None:
            try:
                self._process.wait(10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._process = None

    def _launch(self, port: int) -> None:
        """Start Blender without a window, below normal priority, writing to its own log."""
        if self.blender is None:
            raise EngineError("Blender was not found on this PC.")
        if not self.blender.is_file():
            raise EngineError(f"Blender is not at {self.blender}")
        LOGS.mkdir(parents=True, exist_ok=True)
        self.log = LOGS / f"engine_{datetime.now():%Y%m%d_%H%M%S_%f}.log"
        command = [self.blender, "--background", "--factory-startup", "--python-exit-code", "1"]
        command += ["--python", ROOT / "engine" / "worker.py", "--", "--port", str(port), "--once"]
        flags = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
        with self.log.open("wb") as output:
            self._process = subprocess.Popen(
                [os.fspath(part) for part in command],
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                cwd=ROOT,
                creationflags=flags,
            )

    def _connect(self, port: int) -> None:
        """Connect as soon as the worker listens."""
        deadline = time.monotonic() + self.start_timeout
        while time.monotonic() < deadline:
            if not self.running:
                raise EngineError(f"Blender ended while starting. See {self.log}")
            try:
                self._socket = socket.create_connection(("127.0.0.1", port), timeout=1)
            except OSError:
                time.sleep(0.2)
                continue
            self._partial = b""
            return
        raise EngineError(f"Blender did not answer within {self.start_timeout:g} seconds. See {self.log}")

    def _read_reply(self, deadline: float) -> dict[str, Any]:
        """Return the answer to the last request, passing over late answers to requests that timed out."""
        while True:
            while b"\n" not in self._partial:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError
                self._socket.settimeout(left)
                data = self._socket.recv(65536)
                if not data:
                    raise ConnectionError("The connection was closed.")
                self._partial += data
            line, self._partial = self._partial.split(b"\n", 1)
            reply = json.loads(line)
            if reply["id"] == self._last_id:
                return reply
