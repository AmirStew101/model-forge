"""The web server: the API under /api, and the front end at /."""
import importlib
import importlib.util
import mimetypes
import os
import sys
import threading
import traceback
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from backend.ai_setup import do_step
from backend.alive import Windows
from backend.audit import Audits
from backend.browse import browse
from backend.checker import Checker
from backend.common import APP_VERSION, ROOT, WEB, ForgeError
from backend.companions import beside
from backend.edits import Edits
from backend.first_steps import FirstSteps
from backend.imports import Imports, model_file
from backend.jobs import UNFINISHED, JobRunner
from backend.library import Library
from backend.model_details import check_budgets, check_poses
from backend.notes import Notes
from backend.prop_files import check_folder
from backend.props import Props
from backend.send_game import SendToGame
from backend.settings import Settings
from backend.version import Version

LOCAL_HOSTS = ("127.0.0.1", "localhost")
# Windows can have the wrong type registered for these, and a browser then refuses to run a module.
FILE_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".glb": "model/gltf-binary",
}


class Restart(BaseModel):
    """Whether to wait for the jobs that are not finished."""
    wait: bool = False


class NewModel(BaseModel):
    """The files a new model is made from. One left out is looked for beside the GLB; "" is none."""

    name: str
    glb: str
    blend: str | None = None
    events: str | None = None
    checker_config: str | None = None
    physics_config: str | None = None


class NewVersion(BaseModel):
    """The files a new version is made from. Events left out are looked for beside the GLB; "" is none."""

    glb: str
    events: str | None = None
    label: str | None = None


class ModelChange(BaseModel):
    """What can be changed on a model."""

    current: int | None = None
    name: str | None = None
    blend: str | None = None
    events: str | None = None
    checker_config: str | None = None
    physics_config: str | None = None
    props_folder: str | None = None
    budgets: dict[str, Any] | None = None
    game: dict[str, Any] | None = None
    test_poses: dict[str, Any] | None = None


class SendRequest(BaseModel):
    """The version to send to the game, the current one when none is named, and the `plan` of the preview looked at."""

    version: int | None = None
    plan: str | None = None


class VersionChange(BaseModel):
    """What can be changed on a version."""

    label: str


class NewProp(BaseModel):
    """A thing to show on a bone."""

    name: str
    glb: str
    bone: str
    matrix: Any = None
    group: str | None = None


class PropFiles(BaseModel):
    """The GLB of things the events file places, by thing; without any, those found near the model are used."""

    files: dict[str, str] | None = None


class PropChange(BaseModel):
    """What can be changed on a prop."""

    name: str | None = None
    bone: str | None = None
    matrix: Any = None
    group: str | None = None


class CheckRequest(BaseModel):
    """The clips to check; all of them when none are named."""

    clips: list[str] | None = None


class OneFault(BaseModel):
    """A fault of a clip, by its id."""

    clip: str
    fault: str


class NewNote(BaseModel):
    """A new note on a clip."""

    clip: str | None = None
    version: int
    frame_start: float | None = None
    frame_end: float | None = None
    text: str
    scope: dict[str, Any] = {}


class NoteChange(BaseModel):
    """What can be changed on a note."""

    text: str | None = None
    status: str | None = None
    frame_start: float | None = None
    frame_end: float | None = None
    scope: dict[str, Any] = {}


class NewEdit(BaseModel):
    """An edit made by hand on a clip of the current version."""

    version: int
    clip: str
    kind: str
    # A retime's anchors, a pose's changes and span, or what is done to the events. The edit itself says in words what is
    # wrong with them.
    anchors: Any = None
    events: Any = None
    changes: Any = None
    span: Any = None


class NoteToSend(BaseModel):
    """How a note is sent."""

    accept_losses: bool = False


class Rejection(BaseModel):
    """A line of the user's own to go with a rejected result."""

    reply: str = ""


settings = Settings()
settings.warm_up()
library = Library(settings)
notes = Notes(library)
jobs = JobRunner()
checker = Checker(library, settings, jobs)
edits = Edits(library, notes, settings, jobs, checker)
props = Props(library)
audits = Audits(library, settings, jobs)
imports = Imports(library, settings, jobs, props)
send_to_game = SendToGame(library, settings, jobs)
windows = Windows()
# Set when the app was asked to end; run.py ends it once no job is left.
stop_wanted = threading.Event()
# The same for ending and starting again.
restart_wanted = threading.Event()
version = Version()
first_steps = FirstSteps(library, props, settings)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """End any running program when the server stops."""
    yield
    jobs.stop()


app = FastAPI(title="Model Forge", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


# Errors and safety ------------------------------------------------------------------------------

def error_answer(message: str, status: int) -> JSONResponse:
    """An error in the form the front end reads."""
    return JSONResponse({"error": message}, status)


@app.exception_handler(ForgeError)
async def on_forge_error(_request: Request, error: ForgeError) -> JSONResponse:
    """Answer with a problem's own sentence."""
    return JSONResponse({"error": error.message, **error.details}, error.status)


@app.exception_handler(RequestValidationError)
async def on_bad_request(_request: Request, error: RequestValidationError) -> JSONResponse:
    """Say which part of a request is missing or wrong."""
    first = error.errors()[0]
    field = str(first["loc"][-1])
    if first["type"] == "missing":
        return error_answer(f"The request needs a value for {field}.", 400)
    return error_answer(f"The request's value for {field} is not valid.", 400)


@app.exception_handler(HTTPException)
async def on_http_error(_request: Request, error: HTTPException) -> JSONResponse:
    """Answer for an address that is not there or is used the wrong way."""
    if error.status_code == 404:
        return error_answer("There is nothing at this address.", 404)
    return error_answer(f"{error.detail}.", error.status_code)


@app.exception_handler(Exception)
async def on_unexpected_error(_request: Request, error: Exception) -> JSONResponse:
    """Answer for a fault in the app; the details go to the console."""
    return error_answer(f"Something went wrong in the app: {type(error).__name__}.", 500)


@app.middleware("http")
async def only_this_app(request: Request, answer: Callable[[Request], Awaitable[Response]]) -> Response:
    """Refuse requests sent by other web pages, which could otherwise change settings or run programs."""
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if urlsplit(f"//{host}").hostname not in LOCAL_HOSTS:
        return error_answer("This app answers only on this PC.", 403)
    if origin is not None and urlsplit(origin).netloc != host:
        return error_answer("This request came from another web page.", 403)
    response = await answer(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


# The window -------------------------------------------------------------------------------------

@app.get("/api/alive")
async def stay_alive(request: Request) -> StreamingResponse:
    """A stream the page keeps open, by which the desktop app knows that its window is still there."""
    return StreamingResponse(windows.stream(request), media_type="text/event-stream")


@app.get("/api/status")
def get_status() -> dict[str, Any]:
    """This running app, as the console shows it."""
    unfinished = [job for job in jobs.all() if job["status"] in UNFINISHED]
    running = next((job for job in unfinished if job["status"] == "running"), None)
    return {
        "app_folder": str(ROOT),
        "pid": os.getpid(),
        "windows": windows.count(),
        "job": running,
        "waiting": len(unfinished) - (running is not None),
        "stopping": stop_wanted.is_set(),
        "restarting": restart_wanted.is_set(),
    }


@app.post("/api/stop")
def stop() -> dict[str, bool]:
    """End the app once no job is running or waiting."""
    stop_wanted.set()
    return {"ok": True}


@app.get("/api/version")
def get_version() -> dict[str, Any]:
    """Whether the app's files have changed since it was started, as `app` the version that is running, and as `library`
    a text that differs once a model, a version or a prop was added, changed or removed."""
    return {**version.state(), "app": APP_VERSION, "library": library.stamp()}


@app.post("/api/restart")
def restart(body: Restart | None = None) -> dict[str, bool]:
    """Start the app again, on the same port; refused while a job is running or waiting unless told to wait for it."""
    unfinished = [job for job in jobs.all() if job["status"] in UNFINISHED]
    if unfinished and not (body and body.wait):
        raise ForgeError(f"A job is not finished: {unfinished[0]['title']}.", 409, job=unfinished[0]["title"])
    restart_wanted.set()
    return {"ok": True, "waiting": bool(unfinished)}


# Setting up -------------------------------------------------------------------------------------

@app.get("/api/setup")
def get_setup() -> dict[str, Any]:
    """What the app needs and what of it is there."""
    return first_steps.state()


@app.post("/api/setup/sample")
def add_sample() -> dict[str, Any]:
    """Add the sample model."""
    return first_steps.add_sample()


@app.post("/api/setup/shortcut")
def add_shortcut() -> dict[str, Any]:
    """Make the Desktop shortcut."""
    return {"ok": True, "name": first_steps.add_shortcut()}


@app.post("/api/setup/dismiss")
def dismiss_setup() -> dict[str, bool]:
    """Remember that the Setup panel was closed."""
    first_steps.dismiss()
    return {"ok": True}


@app.post("/api/ai/{provider}/steps/{step}")
def do_ai_step(provider: str, step: str) -> dict[str, Any]:
    """Do a setup step of an installed AI program that is a button: open its own sign-in."""
    return {"ok": True, "text": do_step(provider, step, settings.ai_program(provider), settings.all())}


# Settings ---------------------------------------------------------------------------------------

@app.get("/api/settings")
def get_settings(again: str = "") -> dict[str, Any]:
    """Every setting, which paths exist, and what can be chosen for the AI. `again` names an AI program to look at afresh."""
    if again:
        settings.look_again_at(again)
    return settings.described()


@app.put("/api/settings")
def put_settings(values: dict[str, Any]) -> dict[str, Any]:
    """Change some settings."""
    settings.update(values)
    return settings.described()


@app.get("/api/browse")
def browse_folder(path: str = "", want: str = "file", ext: str = "", inside: str = "", setting: str = "") -> dict[str, Any]:
    """List a folder for the Browse dialog. Without a path it starts at the setting's own, at `inside`, or at home."""
    start = path.strip() or (settings.folder_of(setting) if setting else inside.strip()) or str(Path.home())
    return browse(start, want, ext, inside)


# Models and versions ----------------------------------------------------------------------------

@app.get("/api/models")
def list_models() -> list[dict[str, Any]]:
    """Every model in the library."""
    return library.models()


@app.post("/api/models")
def add_model(body: NewModel) -> dict[str, Any]:
    """Add a model from a GLB, or queue the making of one from another kind of file."""
    if imports.takes(body.glb):
        return {"job": imports.start(body.name, body.glb, body.events, body.checker_config, body.physics_config)}
    files = body.model_dump(include={"glb", "blend", "events", "checker_config", "physics_config"})
    return library.add_model(body.name, **files, finish=props.add_to_new)


@app.get("/api/beside")
def find_beside(glb: str) -> dict[str, str | None]:
    """The files that belong with a GLB, or with another file a model can be made from, by kind."""
    return beside(model_file(glb))


@app.get("/api/models/{model_id}")
def get_model(model_id: str) -> dict[str, Any]:
    """One model and its versions."""
    return library.model(model_id)


@app.patch("/api/models/{model_id}")
def change_model(model_id: str, body: ModelChange) -> dict[str, Any]:
    """Rename a model, choose its current version or change the files it is made with."""
    if body.current is not None:
        edits.refuse_while_working(model_id)
    files = body.model_dump(include={"blend", "events", "checker_config", "physics_config"}, exclude_none=True)
    details: dict[str, Any] = {}
    if body.budgets is not None:
        details["budgets"] = check_budgets(body.budgets)
    if body.props_folder is not None:
        details["props_folder"] = check_folder(body.props_folder)
    if "game" in body.model_fields_set:
        details["game"] = send_to_game.check_place(model_id, body.game)
    if "test_poses" in body.model_fields_set:
        details["test_poses"] = check_poses(body.test_poses or {})
    return library.change_model(model_id, body.current, body.name, files, details)


@app.delete("/api/models/{model_id}")
def remove_model(model_id: str) -> dict[str, bool]:
    """Take a model out of the library."""
    if jobs.busy_with(model_id):
        raise ForgeError("A job on this model has not finished. Remove it afterwards.", 409)
    library.remove_model(model_id)
    edits.remove_workspace(model_id)
    return {"ok": True}


@app.post("/api/models/{model_id}/refresh")
def refresh_model(model_id: str) -> dict[str, Any]:
    """Make a new version when the source file has changed."""
    edits.refuse_while_working(model_id)
    answer = library.refresh(model_id)
    if answer["changed"]:
        queue_comparison(model_id, answer["version"])
    return answer


@app.post("/api/models/{model_id}/versions")
def add_version(model_id: str, body: NewVersion) -> dict[str, int]:
    """Add a version from any file."""
    edits.refuse_while_working(model_id)
    number = library.add_version(model_id, body.glb, body.events, body.label or "")
    queue_comparison(model_id, number)
    return {"version": number}


def queue_comparison(model_id: str, number: int) -> None:
    """Compare a new version with the one before it in the background, so its clips show what changed."""
    def work(_jobs: JobRunner, _job_id: str) -> dict[str, int]:
        """Make the comparison and count what it found."""
        found = library.comparison(model_id, number, number - 1)
        return {part: len(clips) for part, clips in found.items()}

    name = library.record(model_id)["name"]
    jobs.add("compare", model_id, f"Compare versions {number - 1} and {number} of {name}", work)


@app.patch("/api/models/{model_id}/versions/{number}")
def change_version(model_id: str, number: int, body: VersionChange) -> dict[str, Any]:
    """Rename a version's label."""
    return library.rename_version(model_id, number, body.label)


@app.get("/api/models/{model_id}/versions/{number}/glb")
def get_glb(model_id: str, number: int) -> FileResponse:
    """Stream a version's GLB, whole or in part."""
    return FileResponse(library.version_folder(model_id, number) / "model.glb", media_type="model/gltf-binary")


# Props ------------------------------------------------------------------------------------------

@app.get("/api/models/{model_id}/props")
def list_props(model_id: str) -> list[dict[str, Any]]:
    """Every prop of a model."""
    return props.all(model_id)


@app.post("/api/models/{model_id}/props")
def add_prop(model_id: str, body: NewProp) -> dict[str, Any]:
    """Add a prop on a bone."""
    return props.add(model_id, body.name, body.glb, body.bone, body.matrix, body.group)


@app.get("/api/models/{model_id}/props/found")
def find_props(model_id: str) -> dict[str, Any]:
    """The things the events file places and the other things near the model, with the GLBs that were found."""
    return props.found(model_id)


@app.post("/api/models/{model_id}/props/from_events")
def add_props_from_events(model_id: str, body: PropFiles | None = None) -> list[dict[str, Any]]:
    """Make the props the events file places, from the GLBs named or else from those found."""
    if body is None or body.files is None:
        return props.add_found(model_id)
    return props.add_from_events(model_id, body.files)


@app.patch("/api/models/{model_id}/props/{prop_id}")
def change_prop(model_id: str, prop_id: str, body: PropChange) -> dict[str, Any]:
    """Change a prop."""
    return props.change(model_id, prop_id, body.model_dump(exclude_unset=True, exclude_none=True))


@app.delete("/api/models/{model_id}/props/{prop_id}")
def remove_prop(model_id: str, prop_id: str) -> dict[str, bool]:
    """Remove a prop."""
    props.remove(model_id, prop_id)
    return {"ok": True}


@app.get("/api/models/{model_id}/props/{prop_id}/glb")
def get_prop_glb(model_id: str, prop_id: str) -> FileResponse:
    """Stream a prop's GLB, whole or in part."""
    return FileResponse(props.file(model_id, prop_id), media_type="model/gltf-binary")


# Clips, comparison and checks -------------------------------------------------------------------

@app.get("/api/models/{model_id}/versions/{number}/clips")
def get_clips(model_id: str, number: int) -> dict[str, Any]:
    """A version's clips, with their notes, faults and changes counted, and what is known of its bones and events."""
    info = library.info(model_id, number)
    unfinished = notes.unfinished(model_id)
    faults = checker.faults.shown(model_id, number)["clips"]
    base = library.base_of(model_id, number)
    comparison = library.saved_comparison(model_id, number, base) if base else None
    clips = []
    for clip in info["clips"]:
        name = clip["name"]
        clips.append({
            **clip,
            "notes_open": unfinished[name],
            "faults": len(faults[name]) if name in faults else None,
            "changed": is_changed(comparison, name),
        })
    shown = {key: info[key] for key in ("fps", "bone_sets", "parts", "limbs", "events_unmatched")}
    return {**shown, "clips": clips}


def is_changed(comparison: dict[str, Any] | None, name: str) -> bool | None:
    """Whether a clip is new or moves differently; None when the versions have not been compared."""
    if comparison is None:
        return None
    moved = [change["clip"] for change in comparison["changed"] if not change["only_shapes"]]
    return name in moved or name in comparison["added"]


@app.get("/api/models/{model_id}/versions/{number}/compare/{older}")
def get_comparison(model_id: str, number: int, older: int) -> dict[str, Any]:
    """What differs between two versions."""
    return library.comparison(model_id, number, older)


@app.post("/api/models/{model_id}/versions/{number}/check")
def start_check(model_id: str, number: int, body: CheckRequest | None = None) -> dict[str, str]:
    """Queue a check."""
    return {"job": checker.start(model_id, number, body.clips if body else None)}


@app.get("/api/models/{model_id}/versions/{number}/faults")
def get_faults(model_id: str, number: int) -> dict[str, Any]:
    """The faults found in a version: open ones, and apart from them those the user ignores and those the config allows."""
    return checker.faults.shown(model_id, number)


@app.post("/api/models/{model_id}/versions/{number}/faults/ignore")
def ignore_fault(model_id: str, number: int, body: OneFault) -> dict[str, Any]:
    """Ignore a fault of the model for as long as the checks find it. Returns the version's faults."""
    return checker.faults.ignore(model_id, number, body.clip, body.fault)


@app.post("/api/models/{model_id}/versions/{number}/faults/unignore")
def unignore_fault(model_id: str, number: int, body: OneFault) -> dict[str, Any]:
    """List an ignored fault again. Returns the version's faults."""
    return checker.faults.unignore(model_id, number, body.clip, body.fault)


@app.post("/api/models/{model_id}/versions/{number}/faults/fix")
def plan_fix(model_id: str, number: int, body: OneFault) -> dict[str, str]:
    """Queue the working out of a fix. Its result says what would change and holds the edit that makes it, or why there is none."""
    return {"job": edits.plan_fix(model_id, number, body.clip, body.fault)}


@app.post("/api/models/{model_id}/versions/{number}/audit")
def start_audit(model_id: str, number: int) -> dict[str, str]:
    """Queue an audit of the mesh, the textures and the skin."""
    return {"job": audits.start(model_id, number)}


@app.get("/api/models/{model_id}/versions/{number}/audit")
def get_audit(model_id: str, number: int) -> dict[str, Any]:
    """The last audit of a version."""
    return audits.result(model_id, number)


# Send to game -----------------------------------------------------------------------------------

@app.get("/api/models/{model_id}/send/preview")
def preview_send(model_id: str, version: int | None = None) -> dict[str, Any]:
    """What sending would overwrite and run."""
    return send_to_game.preview(model_id, version)


@app.post("/api/models/{model_id}/send")
def start_send(model_id: str, body: SendRequest | None = None) -> dict[str, str]:
    """Send a version to the game."""
    wanted = body or SendRequest()
    return {"job": send_to_game.send(model_id, wanted.version, wanted.plan)}


# Notes ------------------------------------------------------------------------------------------

@app.get("/api/models/{model_id}/notes")
def list_notes(model_id: str) -> list[dict[str, Any]]:
    """Every note on a model."""
    return notes.all(model_id)


@app.post("/api/models/{model_id}/notes")
def add_note(model_id: str, body: NewNote) -> dict[str, Any]:
    """Write a note."""
    return notes.add(model_id, body.model_dump())


@app.patch("/api/models/{model_id}/notes/{note_id}")
def change_note(model_id: str, note_id: str, body: NoteChange) -> dict[str, Any]:
    """Change the parts of a note that the request names."""
    return notes.change(model_id, note_id, body.model_dump(exclude_unset=True))


@app.delete("/api/models/{model_id}/notes/{note_id}")
def remove_note(model_id: str, note_id: str) -> dict[str, bool]:
    """Delete a note."""
    notes.remove(model_id, note_id)
    return {"ok": True}


# Edits -------------------------------------------------------------------------------------------

@app.post("/api/models/{model_id}/notes/{note_id}/send")
def send_note(model_id: str, note_id: str, body: NoteToSend | None = None) -> dict[str, str]:
    """Have the AI work on a note."""
    return {"job": edits.send(model_id, note_id, body.accept_losses if body else False)}


@app.post("/api/models/{model_id}/edits")
def start_edit(model_id: str, body: NewEdit) -> dict[str, str]:
    """Apply an edit made by hand."""
    return {"job": edits.edit(model_id, body.version, body.clip, body.kind, body.model_dump())}


@app.get("/api/models/{model_id}/pending")
def get_pending(model_id: str) -> dict[str, Any] | None:
    """The result that waits for a decision, or null."""
    return edits.pending(model_id)


@app.post("/api/models/{model_id}/pending/accept")
def accept_pending(model_id: str) -> dict[str, Any]:
    """Keep the result; an AI edit's note is then done."""
    edits.accept(model_id)
    return library.model(model_id)


@app.post("/api/models/{model_id}/pending/reject")
def reject_pending(model_id: str, body: Rejection | None = None) -> dict[str, Any]:
    """Put the result aside; an AI edit's note is opened again."""
    edits.reject(model_id, body.reply if body else "")
    return library.model(model_id)


# Jobs -------------------------------------------------------------------------------------------

@app.get("/api/jobs")
def list_jobs() -> list[dict[str, Any]]:
    """The running and waiting jobs, and the last finished ones."""
    return jobs.all()


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    """One job, with its result."""
    return jobs.get(job_id)


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    """Drop a waiting job or end the running one."""
    return edits.cancel(job_id)


# The balance view, a part of its own ------------------------------------------------------------

def add_physics() -> None:
    """Let the balance view add its addresses when it is there. A fault in it is printed and leaves the rest working."""
    if importlib.util.find_spec("backend.physics_api") is None:
        return
    try:
        importlib.import_module("backend.physics_api").register(app, library, jobs, settings)
    except Exception:
        print("The balance view could not be started:", file=sys.stderr)
        traceback.print_exc()


add_physics()


# The front end ----------------------------------------------------------------------------------

for suffix, file_type in FILE_TYPES.items():
    mimetypes.add_type(file_type, suffix)
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
