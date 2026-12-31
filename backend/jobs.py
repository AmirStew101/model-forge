"""Long work, done one piece at a time in the background."""
import queue
import subprocess
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from backend.common import WORKSPACE, ForgeError, new_id, now, read_json, write_json

JOBS_FILE = WORKSPACE / "jobs.json"
FINISHED_SHOWN = 20
UNFINISHED = ("running", "queued")
CANCELLED = "Cancelled."

Work = Callable[["JobRunner", str], Any]


def end_process_tree(process: subprocess.Popen[bytes]) -> None:
    """End a program and everything it started."""
    subprocess.run(
        ["taskkill", "/T", "/F", "/PID", str(process.pid)],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


class JobRunner:
    """A queue with one worker thread, so two heavy programs never run together."""

    def __init__(self) -> None:
        """Load the earlier jobs, mark those that were cut short, and start the worker."""
        self._lock = threading.Lock()
        self._jobs: list[dict[str, Any]] = read_json(JOBS_FILE, [])
        # The jobs that the last closing of the app cut short.
        self.cut_short: list[dict[str, Any]] = [job for job in self._jobs if job["status"] in UNFINISHED]
        for job in self.cut_short:
            job.update(status="failed", ended=now(), error="The app was closed before this finished.")
        self._waiting: queue.Queue[tuple[str, Work]] = queue.Queue()
        self._running = ""
        self._cancelled = False
        self._stopping = False
        self._end_program: Callable[[], None] | None = None
        threading.Thread(target=self._work, name="jobs", daemon=True).start()

    def add(self, kind: str, model: str, title: str, work: Work, **details: Any) -> str:
        """Queue a piece of work and return the id of its job. Details are kept on its record."""
        job = {
            "id": new_id(),
            "kind": kind,
            "model": model,
            "title": title,
            "status": "queued",
            "progress": None,
            "started": None,
            "ended": None,
            **details,
        }
        with self._lock:
            self._jobs.append(job)
            self._save()
        self._waiting.put((job["id"], work))
        return job["id"]

    def all(self) -> list[dict[str, Any]]:
        """The running job, the waiting ones, then the last finished, newest first; without results."""
        with self._lock:
            jobs = [{key: value for key, value in job.items() if key != "result"} for job in self._jobs]
        running = [job for job in jobs if job["status"] == "running"]
        queued = [job for job in jobs if job["status"] == "queued"]
        finished = [job for job in jobs if job["status"] not in UNFINISHED]
        finished.sort(key=lambda job: job["ended"], reverse=True)
        return running + queued + finished[:FINISHED_SHOWN]

    def get(self, job_id: str) -> dict[str, Any]:
        """One job, with its result when it is done."""
        with self._lock:
            return dict(self._find(job_id))

    def is_busy(self) -> bool:
        """Whether any job is running or waiting."""
        with self._lock:
            return any(job["status"] in UNFINISHED for job in self._jobs)

    def busy_with(self, model: str, kinds: tuple[str, ...] | None = None) -> bool:
        """Whether a job on this model, of some kinds or of any, is running or waiting."""
        with self._lock:
            return any(
                job["model"] == model and job["status"] in UNFINISHED and (kinds is None or job["kind"] in kinds)
                for job in self._jobs
            )

    def cancel(self, job_id: str) -> dict[str, Any]:
        """Drop a waiting job, or end the program of the running one."""
        with self._lock:
            job = self._find(job_id)
            if job["status"] not in UNFINISHED:
                raise ForgeError("This job has already ended.", 409)
            if job_id == self._running:
                self._cancelled = True
                end_program = self._end_program
            else:
                job.update(status="cancelled", ended=now(), error=CANCELLED)
                self._save()
                end_program = None
        if end_program is not None:
            end_program()
        return self.get(job_id)

    def step(self, text: str) -> None:
        """Say what the running job is doing now; a cancelled job goes no further."""
        self.check_cancelled()
        self._update(self._running, step=text)

    def tell(self, **values: Any) -> None:
        """Put something the user should see on the running job's record."""
        self._update(self._running, **values)

    @property
    def cancelled(self) -> bool:
        """Whether the user cancelled the running job."""
        return self._cancelled

    def check_cancelled(self) -> None:
        """Stop the running job here when it has been cancelled or the app is closing."""
        if self._stopping:
            raise ForgeError("The app was closed before this finished.")
        if self._cancelled:
            raise ForgeError(CANCELLED)

    @contextmanager
    def ended_by(self, end_program: Callable[[], None]) -> Iterator[None]:
        """Have a cancel call this for as long as the body runs."""
        with self._lock:
            self.check_cancelled()
            self._end_program = end_program
        try:
            yield
        finally:
            self._end_program = None
        self.check_cancelled()

    def run_program(
        self,
        command: list[str] | str,
        log: Path,
        environment: dict[str, str],
        folder: Path | None = None,
        input_file: Path | None = None,
        longest: float | None = None,
    ) -> int:
        """Run a program for the current job at low priority, with its output in a log file; return its exit code.

        One that runs for more than `longest` seconds is ended.
        """
        log.parent.mkdir(parents=True, exist_ok=True)
        flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        given = input_file.open("rb") if input_file else None
        try:
            with log.open("wb") as output:
                self.check_cancelled()
                process = subprocess.Popen(
                    command,
                    stdin=given or subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    env=environment,
                    cwd=folder,
                    creationflags=flags,
                )
                try:
                    with self.ended_by(lambda: end_process_tree(process)):
                        return process.wait(longest)
                except subprocess.TimeoutExpired as error:
                    raise ForgeError(f"It was ended after {longest / 60:g} minutes.") from error
                finally:
                    if process.poll() is None:
                        end_process_tree(process)
        except OSError as error:
            program = command if isinstance(command, str) else command[0]
            raise ForgeError(f"{program} could not be started: {error.strerror}.") from error
        finally:
            if given:
                given.close()

    def stop(self) -> None:
        """End the program that is running, because the app is closing."""
        with self._lock:
            self._stopping = True
            end_program = self._end_program
        if end_program is not None:
            end_program()

    def _find(self, job_id: str) -> dict[str, Any]:
        """The record of a job."""
        for job in self._jobs:
            if job["id"] == job_id:
                return job
        raise ForgeError("There is no such job.", 404)

    def _work(self) -> None:
        """Do the queued work, one job after another, for as long as the app is open."""
        while True:
            job_id, work = self._waiting.get()
            with self._lock:
                job = next((job for job in self._jobs if job["id"] == job_id), None)
                if job is None or job["status"] != "queued":
                    continue
                self._running, self._cancelled = job_id, False
                job.update(status="running", started=now())
                self._save()
            try:
                result = work(self, job_id)
            except Exception as error:
                status = "cancelled" if self._cancelled else "failed"
                self._update(job_id, status=status, ended=now(), error=self._reason(error))
            else:
                self._update(job_id, status="done", progress=1, ended=now(), result=result)
            self._running = ""

    def _reason(self, error: Exception) -> str:
        """Why a job failed, in a sentence."""
        if self._cancelled:
            return CANCELLED
        if isinstance(error, ForgeError):
            return error.message
        return f"It stopped on an unexpected problem: {error!r}"

    def _update(self, job_id: str, **values: Any) -> None:
        """Change a job's record."""
        with self._lock:
            for job in self._jobs:
                if job["id"] == job_id:
                    job.update(values)
            self._save()

    def _save(self) -> None:
        """Write the records to disk, forgetting finished jobs too old to be shown."""
        finished = [job for job in self._jobs if job["status"] not in UNFINISHED]
        forgotten = {job["id"] for job in finished[:-FINISHED_SHOWN]}
        self._jobs = [job for job in self._jobs if job["id"] not in forgotten]
        write_json(JOBS_FILE, self._jobs)
