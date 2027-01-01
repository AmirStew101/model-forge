"""Prove that this install works: the whole chain on the sample character, in a temporary library on a spare port."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.common import ROOT, ForgeError, read_json
from backend.settings import Settings
from engine.client import free_port

HOST = "127.0.0.1"
START_SECONDS = 60
JOB_SECONDS = 180
AI_SECONDS = 1800
STANDIN = ROOT / "backend" / "standin_ai.py"
OWN_TOOLS = ("python_numpy", "checker_dir", "modeling_scripts_dir")
RETIME = [[0, 0], [16, 20], [36, 40]]
POSE = {"bone": "forearm.L", "rotation": [0.0, 0.10452846, 0.0, 0.9945219]}
NOTE = "Raise the right hand a little higher at the top of the lift."
# A made-up calls file: a moment for a clip of the sample, and one for a clip that the sample does not have.
CALLS = {
    "strike": {"moments": [[12, "play_sound", ["swish"]]]},
    "sword_swing": {"moments": [[3, "play_sound", ["grunt"]]]},
}


class Failed(Exception):
    """A step that did not do what it should, in one sentence."""


class TestApp:
    """The app running by itself on a spare port, with its library and logs in a temporary folder."""

    def __init__(self, folder: Path) -> None:
        """Start it with the user's settings, but with the tools that come with the app and none of the user's library."""
        self.port = free_port()
        self.folder = folder
        (folder / "workspace").mkdir()
        settings = {name: value for name, value in Settings().all().items() if name not in OWN_TOOLS}
        self.ai_folder = ai_folder(folder, settings)
        self.real_ai = {
            "ai_provider": settings["ai_provider"],
            "ai.custom.command": settings["ai.custom.command"],
            "ai_workspace_root": str(self.ai_folder),
            "hide_user_name": settings["hide_user_name"],
        }
        # The stand-in sends nothing anywhere, so its folder may show the user's name.
        settings.update({
            "ai_provider": "custom",
            "ai.custom.command": f'"{sys.executable}" "{STANDIN}" {{brief}}',
            "ai_workspace_root": str(folder / "standin"),
            "hide_user_name": False,
        })
        (folder / "workspace" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        environment = {
            **os.environ,
            "MODEL_FORGE_WORKSPACE": str(folder / "workspace"),
            "MODEL_FORGE_LOGS": str(folder / "logs"),
        }
        self._output = (folder / "server.log").open("wb")
        self._process = subprocess.Popen(
            [sys.executable, "-B", str(ROOT / "run.py"), "--no-window", "--port", str(self.port)],
            stdin=subprocess.DEVNULL, stdout=self._output, stderr=subprocess.STDOUT, env=environment, cwd=ROOT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def wait(self) -> None:
        """Wait until it answers."""
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            try:
                self.ask("GET", "/jobs")
                return
            except OSError:
                if self._process.poll() is not None:
                    break
                time.sleep(0.3)
        lines = (self.folder / "server.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
        raise Failed(f"The app did not start: {lines[-1] if lines else 'it wrote nothing'}")

    def ask(self, method: str, address: str, body: dict[str, Any] | None = None) -> Any:
        """Send a request and return the answer; a refusal is a failed step."""
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            f"http://{HOST}:{self.port}/api{address}", data, {"Content-Type": "application/json"}, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            raise Failed(json.load(error)["error"]) from error

    def do_job(self, address: str, body: dict[str, Any] | None = None, seconds: float = JOB_SECONDS) -> dict[str, Any]:
        """Start a job, wait for it and return it; one that fails is a failed step."""
        job = self.ask("POST", address, body or {})["job"]
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            state = self.ask("GET", f"/jobs/{job}")
            if state["status"] == "done":
                return state
            if state["status"] in ("failed", "cancelled"):
                raise Failed(state["error"])
            time.sleep(0.5)
        self.ask("POST", f"/jobs/{job}/cancel", {})
        raise Failed(f"It was not done after {seconds:g} seconds.")

    def stop(self) -> None:
        """End it and everything it started."""
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(self._process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW
        )
        self._process.wait()
        self._output.close()


def ai_folder(folder: Path, settings: dict[str, Any]) -> Path:
    """Where the test's AI note is worked on: inside the user's own AI folder when their name is kept from the AI."""
    if settings["hide_user_name"]:
        return Path(settings["ai_workspace_root"]) / "selftest"
    return folder / "ai"


def need(is_true: bool, what: str) -> None:
    """Fail the step unless something holds."""
    if not is_true:
        raise Failed(what)


class SelfTest:
    """The steps, each building on the ones before."""

    def __init__(self, app: TestApp, made: Path) -> None:
        """Keep the running app and where the fresh sample goes."""
        self.app = app
        self.made = made
        self.model = ""

    def make_sample(self) -> str:
        """Blender builds the sample character from nothing."""
        script = ROOT / "samples" / "make_sample.py"
        environment = {**os.environ, "MODEL_FORGE_LOGS": str(self.app.folder / "logs")}
        done = subprocess.run(
            [sys.executable, "-B", str(script), str(self.made)], capture_output=True, text=True, timeout=JOB_SECONDS, env=environment,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        lines = (done.stderr or done.stdout).strip().splitlines()
        need(done.returncode == 0, lines[-1] if lines else "Blender did not make it.")
        return f"{len(list(self.made.iterdir()))} files"

    def add_sample(self) -> str:
        """The sample that comes with the app is added to the library."""
        model = self.app.ask("POST", "/setup/sample", {})
        self.model = f"/models/{model['id']}"
        clips = self.app.ask("GET", f"{self.model}/versions/1/clips")["clips"]
        need(len(clips) == 4 and clips[0]["props"] is not None, "The sample's clips were not read as they should be.")
        return f"{len(clips)} clips, {len(self.app.ask('GET', f'{self.model}/props'))} prop"

    def compare(self) -> str:
        """The character just made and the one that came with the app are the same."""
        self.app.ask("POST", f"{self.model}/versions", {"glb": str(self.made / "sample.glb"), "events": str(self.made / "sample_events.json")})
        found = self.app.ask("GET", f"{self.model}/versions/2/compare/1")
        need(len(found["same"]) == 4, f"{len(found['changed'])} clips differ from the sample that comes with the app.")
        return "4 clips the same"

    def check(self) -> str:
        """The animation checker measures the sample against its own limits."""
        self.app.do_job(f"{self.model}/versions/1/check")
        faults = self.app.ask("GET", f"{self.model}/versions/1/faults")["clips"]
        need(len(faults) == 4 and not any(faults.values()), "The checker found faults in the sample, which has none.")
        return "4 clips, no faults"

    def balance(self) -> str:
        """The balance is measured."""
        self.app.do_job(f"{self.model}/versions/1/physics", {"clips": ["idle", "walk"]})
        found = self.app.ask("GET", f"{self.model}/versions/1/physics/walk")
        need(found["ran"] and bool(found["contacts"]), "No foot was found on the floor in the walk.")
        return f"{len(found['findings'])} findings on the walk"

    def audit(self) -> str:
        """Blender measures the mesh, and the Blender file matches the GLB."""
        self.app.do_job(f"{self.model}/versions/1/audit")
        found = self.app.ask("GET", f"{self.model}/versions/1/audit")
        fails = [finding["text"] for finding in found["findings"] if finding["level"] == "fail"]
        need(not fails, fails[0] if fails else "")
        need(found["blend_behind"] == [], "The sample's Blender file does not match its GLB.")
        return f"{len(found['meshes'])} meshes, {sum(mesh['triangles'] for mesh in found['meshes'])} triangles"

    def retime(self) -> str:
        """A retime goes through the whole chain, and its result is kept."""
        body = {"version": 1, "clip": "strike", "kind": "retime", "anchors": RETIME}
        summary = self.app.do_job(f"{self.model}/edits", body)["summary"]
        version = self.keep("strike")
        clip = next(clip for clip in self.app.ask("GET", f"{self.model}/versions/{version}/clips")["clips"] if clip["name"] == "strike")
        need(clip["frames"] == 40 and clip["hit_windows"] == [[22, 26]], "The retimed clip does not have its new frames.")
        return summary

    def pose(self) -> str:
        """A pose goes through the whole chain, and its result is kept."""
        version = self.app.ask("GET", self.model)["current"]
        span = {"mode": "range", "start": 10, "end": 20, "blend": 3}
        body = {"version": version, "clip": "idle", "kind": "pose", "changes": [POSE], "span": span}
        summary = self.app.do_job(f"{self.model}/edits", body)["summary"]
        self.keep("idle")
        return summary

    def ask_standin(self) -> str:
        """A stand-in for the AI does a note through the whole chain; what it changed besides is put back."""
        current = self.app.ask("GET", self.model)["current"]
        note = self.app.ask("POST", f"{self.model}/notes", {"clip": "strike", "version": current, "text": "stand-in"})
        self.app.do_job(f"{self.model}/notes/{note['id']}/send")
        put_back = self.app.ask("GET", f"{self.model}/pending")["put_back"]
        need(bool(put_back), "What the stand-in changed outside the note was not noticed.")
        self.keep("strike")
        return f"strike changed, {', '.join(put_back)} put back"

    def add_from_glb_alone(self) -> str:
        """A GLB in a game's folder is added by name and path only: what lies beside it is taken, the rest worked out."""
        game = self.app.folder / "game"
        game.mkdir()
        glb, calls = game / "hero.glb", game / "hero.calls.json"
        shutil.copyfile(ROOT / "samples" / "sample.glb", glb)
        calls.write_text(json.dumps(CALLS), encoding="utf-8")
        shield = game / "shield.glb"
        shutil.copyfile(ROOT / "samples" / "hammer.glb", shield)
        game_before = self.app.ask("GET", "/settings")["game_dir"]
        self.app.ask("PUT", "/settings", {"game_dir": str(game)})
        found = self.app.ask("GET", f"/beside?glb={urllib.parse.quote(str(glb))}")
        expected = {"blend": None, "events": str(calls), "checker_config": None, "physics_config": None}
        need(found == expected, "The files beside the GLB were not found as they should be.")

        library_before = self.app.ask("GET", "/version")["library"]
        model = self.app.ask("POST", "/models", {"name": "Hero", "glb": str(glb)})
        need(self.app.ask("GET", "/version")["library"] != library_before, "The library does not say that it changed.")
        address = f"/models/{model['id']}"
        answer = self.app.ask("GET", f"{address}/versions/1/clips")
        clips = {clip["name"]: clip for clip in answer["clips"]}
        beats = [(beat["frame"], beat["label"]) for beat in clips["strike"]["beats"]]
        kept = read_json(self.app.folder / "workspace" / "models" / model["id"] / "versions" / "1" / "events.json", {})
        events = {name: entry["events"] for name, entry in kept.get("clips", {}).items() if entry["events"]}
        event = {"frame": 12, "event": "play_sound", "arguments": ["swish"]}
        need(beats == [(12, "play_sound")], "The calls file's moment is not a beat of its clip.")
        need(events == {"strike": [event]}, "The calls file was not kept as events with their arguments.")
        need(answer["events_unmatched"] == ["sword_swing"], "The row that fits no clip is not listed.")
        looping = sorted(name for name, clip in clips.items() if clip["loop"])
        need(looping == ["idle", "walk"], f"The clips taken as loops are: {', '.join(looping) or 'none'}.")
        titles = sorted(part["title"] for part in answer["parts"])
        limbs = sorted(f"{side} {part}" for side in ("Left", "Right") for part in ("arm", "hand", "leg", "foot"))
        need(titles == limbs, "The parts of the arms and legs were not found.")
        need(answer["limbs"] == {"arms": 2, "legs": 2, "legs_checked": 2, "knees_checked": 2}, "The arms and legs were not counted as they should be.")
        need(model["source"]["glb"] == str(glb) and model["game"] == {"glb_to": str(glb)}, "The model has no place in the game.")
        offered = self.app.ask("GET", f"{address}/props/found")
        only_shield = {"placed": [], "beside": [{"name": "shield", "glb": str(shield)}], "more": False, "folder": None}
        need(offered == only_shield, "The thing beside the GLB is not offered.")
        need(self.app.ask("GET", f"{address}/props") == [], "The thing beside the GLB was added without being asked for.")

        self.app.do_job(f"{address}/versions/1/check")
        faults = self.app.ask("GET", f"{address}/versions/1/faults")["clips"]
        failed = [f"{name}: {listed[0]['text']}" for name, listed in faults.items() if listed]
        need(len(faults) == 4 and not failed, f"The checks did not pass every clip. {'; '.join(failed)}")
        self.app.ask("DELETE", address)
        self.app.ask("PUT", "/settings", {"game_dir": game_before})
        return f"{len(clips)} clips, {len(titles)} parts, 1 thing offered, no faults"

    def ask_ai(self) -> str:
        """The chosen AI does one note, and its result is put aside."""
        need(bool(self.app.real_ai["ai_provider"]), "No AI is chosen. Choose one with --set ai_provider=...")
        self.app.ask("PUT", "/settings", self.app.real_ai)
        current = self.app.ask("GET", self.model)["current"]
        note = self.app.ask("POST", f"{self.model}/notes", {"clip": "strike", "version": current, "frame_start": 16, "text": NOTE})
        self.app.do_job(f"{self.model}/notes/{note['id']}/send", seconds=AI_SECONDS)
        waiting = self.app.ask("GET", f"{self.model}/pending")
        need(bool(waiting["report"]), "The AI left no report.")
        self.app.ask("POST", f"{self.model}/pending/reject", {})
        return "the note came back with a result"

    def keep(self, clip: str) -> int:
        """Look at the result that waits: only the one clip may differ. Then accept it and return its version."""
        waiting = self.app.ask("GET", f"{self.model}/pending")
        found = self.app.ask("GET", f"{self.model}/versions/{waiting['version']}/compare/{waiting['base']}")
        changed = [change["clip"] for change in found["changed"]]
        need(changed == [clip] and len(found["same"]) == 3, f"Clips that should have stayed as they were differ: {', '.join(changed)}.")
        self.app.ask("POST", f"{self.model}/pending/accept", {})
        return waiting["version"]


def run_step(title: str, step: Callable[[], str]) -> bool:
    """Do one step and print how it went and how long it took."""
    started = time.monotonic()
    try:
        words, is_done = step(), True
    except (Failed, ForgeError, OSError, subprocess.TimeoutExpired, KeyError, StopIteration) as error:
        words, is_done = str(error) or type(error).__name__, False
    print(f"{'pass' if is_done else 'FAIL'}  {title} ({time.monotonic() - started:.1f} s): {words}", flush=True)
    return is_done


def run_selftest(with_ai: bool) -> int:
    """Do every step and return 0 when all of them passed. Nothing is left behind."""
    settings = Settings()
    problem = settings.edits_problem()
    if problem:
        print(f"The self-test needs Blender. {problem}")
        return 1
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="model_forge_test_", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        app = TestApp(folder)
        test = SelfTest(app, folder / "sample")
        steps = [
            ("Start the app on a spare port", lambda: app.wait() or f"port {app.port}"),
            ("Make the sample with Blender", test.make_sample),
            ("Add the sample", test.add_sample),
            ("Compare two versions", test.compare),
            ("Run the checker", test.check),
            ("Measure the balance", test.balance),
            ("Audit the model", test.audit),
            ("Retime a clip", test.retime),
            ("Pose a bone", test.pose),
            ("Send a note to a stand-in for the AI", test.ask_standin),
            ("Add a model from its GLB alone", test.add_from_glb_alone),
        ]
        if with_ai:
            steps.append(("Send a note to the AI", test.ask_ai))
        try:
            passed = 0
            for title, step in steps:
                if not run_step(title, step):
                    break
                passed += 1
            if with_ai and test.model:
                app.ask("DELETE", test.model)
                if app.ai_folder.is_dir():
                    app.ai_folder.rmdir()
        finally:
            app.stop()
    is_done = passed == len(steps)
    print(f"{passed} of {len(steps)} steps passed in {time.monotonic() - started:.0f} s." + ("" if is_done else " The later steps need the failed one."))
    return 0 if is_done else 1
