// The bar under the top bar that says the app was updated, or that loading the page again waits for unfinished work, with
// the way to finish either.

import {isDialogOpen} from "./dialogs.js";
import {el, setOff, tip} from "./dom.js";
import {isActive, state, watch} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";
import {restartLater, restartNow} from "./update.js";

/** What the bar says, by `state.update`. */
const LINES = {
	old: OFF.older_app,
	changed: "Model Forge was updated. Restart it to finish.",
	waiting: "Model Forge restarts when the job is done.",
	restarting: "Restarting. This takes a few seconds…",
	reload: "Model Forge was restarted. Finish what you are writing or changing, then load the window again.",
	lost: "Model Forge did not come back. Close this window, wait about 20 seconds, and open Model Forge again.",
};

/** What it says beside that while a Refresh waits. */
const HELD = "Finish what you are writing or changing, then load the window again.";

/** Build the bar and keep it up to date. It is hidden while there is nothing to do. */
export function buildUpdateBar(root) {
	const line = el("span", {role: "status"});
	const held = el("span", {role: "status"});
	const error = el("span", {className: "form-error", role: "alert"});

	/** Build a button named after its description. `run` may throw, and then the bar says why. */
	function buildButton(name, run) {
		const button = el("button", {textContent: TIPS[name].name, dataset: tip(name)});
		button.onclick = async () => {
			setOff(button, OFF.busy);
			error.textContent = "";
			try {
				await run();
			}
			catch (failure) {
				error.textContent = failure.message;
				// Another job than those this page knows of can be running.
				later.hidden = false;
			}
			setOff(button, null);
		};
		return button;
	}

	const now = buildButton("restart_now", restartNow);
	const later = buildButton("restart_later", restartLater);
	const again = buildButton("reload_page", () => location.reload());
	root.append(line, error, now, later, held, again);

	/** Show what there is to do. */
	function draw() {
		const {update, reloadHeld} = state;
		const isBusy = state.jobs.some(isActive);
		root.hidden = update === null && !reloadHeld;
		line.textContent = LINES[update] ?? "";
		line.hidden = update === null;
		// The line after a restart asks for the same.
		held.textContent = reloadHeld && update !== "reload" ? HELD : "";
		held.hidden = held.textContent === "";
		now.hidden = update !== "changed";
		setOff(now, isBusy ? OFF.job_runs : null);
		later.hidden = update !== "changed" || !isBusy;
		// A held reload can be asked for from over a window, so its line has to be seen and used there.
		const isHeld = update === "reload" || reloadHeld;
		again.hidden = !isHeld;
		root.classList.toggle("held", isHeld);
		root.inert = !isHeld && isDialogOpen();
	}

	watch(["update"], () => {
		error.textContent = "";
	});
	watch(["update", "reloadHeld", "jobs"], draw);
	draw();
}
