// The bar under the top bar that says the app was updated, with the way to finish that.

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

/** Build the bar and keep it up to date. It is hidden while there is nothing to do. */
export function buildUpdateBar(root) {
	const line = el("span", {role: "status"});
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
	root.append(line, error, now, later, again);

	/** Show what there is to do. */
	function draw() {
		const {update} = state;
		const isBusy = state.jobs.some(isActive);
		root.hidden = update === null;
		line.textContent = LINES[update] ?? "";
		now.hidden = update !== "changed";
		setOff(now, isBusy ? OFF.job_runs : null);
		later.hidden = update !== "changed" || !isBusy;
		again.hidden = update !== "reload";
	}

	watch(["update"], () => {
		error.textContent = "";
	});
	watch(["update", "jobs"], draw);
	draw();
}
