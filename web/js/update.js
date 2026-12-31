// Keeps the window and the app behind it the same version: notices an update, restarts the app and loads the page again.

import * as api from "./api.js";
import {activePose, activeRetime, setState, state} from "./state.js";

/** How often, and for how long, a restarting app is asked whether it is back, in milliseconds. */
const ASK_EVERY = 500;
const ASK_FOR = 60000;

/** Fingerprint of the files the app was started from when this page first asked, or null while that is unknown. */
let firstStart = null;

/** Whether something would be lost by loading the page again: an edit not applied yet, or words not sent yet. */
function hasUnsaved() {
	const fields = [...document.querySelectorAll("#panels textarea, #dialog input, #dialog textarea")];
	return Boolean(activePose() || activeRetime() || fields.some((field) => field.value.trim() !== "" && !field.readOnly));
}

/** Load the page again, or leave that to the user when something would be lost. */
function reload() {
	if (hasUnsaved()) {
		setState({update: "reload"});
	}
	else {
		location.reload();
	}
}

/** Read which version the app is, and say in `state.update` what there is to do about it. */
export async function readVersion() {
	let version;
	try {
		version = await api.getVersion();
	}
	catch (error) {
		if (error.isOlderApp) {
			setState({update: "old"});
			return;
		}
		throw error;
	}
	firstStart ??= version.started;
	if (version.started !== firstStart) {
		// It was started from other files since, so this page is from before.
		reload();
	}
	else if (!version.changed) {
		setState({update: null});
	}
	else if (state.update !== "waiting") {
		setState({update: "changed"});
	}
}

/** Wait until the app answers as one that runs its new files, and load the page again. */
async function waitForStart() {
	const giveUp = Date.now() + ASK_FOR;
	while (Date.now() < giveUp) {
		await new Promise((resolve) => {
			setTimeout(resolve, ASK_EVERY);
		});
		const version = await api.getVersion().catch(() => null);
		if (version && (!version.changed || version.started !== firstStart)) {
			reload();
			return;
		}
	}
	setState({update: "lost"});
}

/** Restart the app now. It refuses while a job runs, and says which. */
export async function restartNow() {
	await api.restart(false);
	setState({update: "restarting"});
	await waitForStart();
}

/** Restart the app when the running job is done. The stream in alive.js notices when it is back. */
export async function restartLater() {
	await api.restart(true);
	setState({update: "waiting"});
}
