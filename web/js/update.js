// Keeps the window in step with the app behind it: notices an update, restarts the app, loads the page again, which is
// also how Refresh loads it, and notices a change to the library.

import {followLibrary} from "./actions.js";
import * as api from "./api.js";
import {hasUnsentNote} from "./panel_notes.js";
import {placesMark, placesSent} from "./props.js";
import {activePose, activeRetime, setState, state} from "./state.js";

/** How often, and for how long, a restarting app is asked whether it is back, in milliseconds. */
const ASK_EVERY = 500;
const ASK_FOR = 60000;

/** How often a held Refresh looks whether the work it waits for is done, in milliseconds. */
const LOOK_HELD = 500;

/** How often a window in view asks whether the library has changed, in milliseconds. */
const LOOK_EVERY = 3000;

/** Fingerprint of the files the app was started from when this page first asked, or null while that is unknown. */
let firstStart = null;

/**
 * Whether places of props are still on their way to the app, which takes a moment. `then` is then run when those are
 * there.
 */
function isSending(then) {
	if (placesMark() !== null) {
		return false;
	}
	placesSent().then(then);
	return true;
}

/** Whether something would be lost by loading the page again: an edit not applied yet, or words or places not sent yet. */
function hasUnsaved() {
	// A note or a reject line is unsent as long as it holds words. A field of a window is filled by the app, so it counts
	// only once the person has changed it; a switch or a slider is kept as it is moved.
	const words = [...document.querySelectorAll("#pending input, #panels textarea")];
	const fields = [...document.querySelectorAll("#dialog input:not([type='checkbox'], [type='range']), #dialog textarea")];
	return Boolean(activePose() || activeRetime() || hasUnsentNote() || placesMark() === null
		|| words.some((field) => field.value.trim() !== "" && !field.readOnly)
		|| fields.some((field) => field.value !== field.defaultValue && !field.readOnly));
}

/** Load the page again for an app that was restarted, or leave that to the user when something would be lost. */
function reload() {
	if (isSending(reload)) {
		return;
	}
	if (hasUnsaved()) {
		setState({update: "reload"});
	}
	else {
		location.reload();
	}
}

/**
 * Load the page again because it was asked for. When something would be lost the bar says so, for as long as that is so.
 * With `isNeeded` the page is then loaded by itself, because what it shows is no longer there.
 */
export function refresh(isNeeded = false) {
	if (isSending(() => refresh(isNeeded))) {
		return;
	}
	if (!hasUnsaved()) {
		location.reload();
		return;
	}
	if (state.reloadHeld && !isNeeded) {
		return;
	}
	setState({reloadHeld: true});
	const timer = setInterval(() => {
		if (hasUnsaved()) {
			return;
		}
		clearInterval(timer);
		setState({reloadHeld: false});
		if (isNeeded) {
			location.reload();
		}
	}, LOOK_HELD);
}

/** Take in the library when `version`, the app's answer, says that it is no longer as the page read it. */
async function readLibrary(version) {
	if (!(await followLibrary(version.library))) {
		// The last model is gone, and the page shows an empty library as it opens.
		refresh(true);
	}
}

/**
 * Ask every few seconds, while the window can be seen, whether the library has changed, and at once when it comes back
 * into view. A model that a program adds then shows by itself.
 */
export function watchLibrary() {
	let isLooking = false;

	/** Ask once, unless the window is hidden or the last question is still out. */
	async function look() {
		if (isLooking || document.visibilityState !== "visible") {
			return;
		}
		isLooking = true;
		try {
			await readLibrary(await api.getVersion());
		}
		catch (error) {
			// Not shown: an app that is away is told of by the bar and by whatever the person does next.
			console.warn(error);
		}
		isLooking = false;
	}

	setInterval(look, LOOK_EVERY);
	document.addEventListener("visibilitychange", look);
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
