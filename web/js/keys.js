// Keyboard control of the clip list and the player.

import {selectNeighbor} from "./clips.js";
import {isDialogOpen, closeDialog} from "./dialogs.js";
import {showHelp} from "./help_dialog.js";
import {step, togglePlay} from "./player.js";
import {isRetiming, nudgeSelected} from "./retime.js";

/** What each key does. */
const KEY_ACTIONS = {
	" ": togglePlay,
	ArrowLeft: () => step(-1),
	ArrowRight: () => step(1),
	ArrowUp: () => selectNeighbor(-1),
	ArrowDown: () => selectNeighbor(1),
};

/** Whether a key pressed on this element belongs to the element, such as a letter or an arrow in a text field. */
function belongsToElement(target, key) {
	if (target.matches("[data-clip-filter]")) {
		return key !== "ArrowUp" && key !== "ArrowDown";
	}
	if (target.matches("input, textarea, select")) {
		return true;
	}
	return key === " " && target.matches("button");
}

/**
 * Take a key for the beats while they can be moved: Left and Right move the selected one, with Alt everything after it
 * too. Alt itself is kept from the browser, which would open its menu or go back a page. Returns whether it was taken.
 */
function takeRetimeKey(event) {
	if (!isRetiming() || event.ctrlKey || event.metaKey) {
		return false;
	}
	if (event.key === "Alt") {
		return true;
	}
	if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
		return false;
	}
	return nudgeSelected(event.key === "ArrowLeft" ? -1 : 1, event.altKey) || event.altKey;
}

/** Start listening for keys on the whole page. */
export function listenForKeys() {
	document.addEventListener("keydown", (event) => {
		if (event.key === "F1") {
			event.preventDefault();
			if (!isDialogOpen()) {
				showHelp();
			}
			return;
		}
		if (isDialogOpen()) {
			if (event.key === "Escape") {
				closeDialog();
			}
			return;
		}

		if (!belongsToElement(event.target, event.key) && takeRetimeKey(event)) {
			event.preventDefault();
			return;
		}

		const action = KEY_ACTIONS[event.key];
		const modified = event.ctrlKey || event.altKey || event.metaKey;
		if (!action || modified || belongsToElement(event.target, event.key)) {
			return;
		}
		event.preventDefault();
		action();
	});

	// The browser opens its menu when Alt is let go.
	document.addEventListener("keyup", (event) => {
		if (event.key === "Alt" && isRetiming()) {
			event.preventDefault();
		}
	});

	// A button or picker used with the mouse gives the keyboard back, so Space still plays after a click.
	document.addEventListener("click", (event) => {
		if (event.detail > 0) {
			event.target.closest("button")?.blur();
		}
	});
	document.addEventListener("change", (event) => {
		if (event.target.matches("select")) {
			event.target.blur();
		}
	});
}
