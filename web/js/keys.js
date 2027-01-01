// Keyboard control of the clip list, the player, the selection and undo, and the keys for Help and Refresh.

import {selectNeighbor} from "./clips.js";
import {isDialogOpen, closeDialog} from "./dialogs.js";
import {showHelp} from "./help_dialog.js";
import {redo, undo} from "./history.js";
import {aboveReason, belowReason, historyReason} from "./off.js";
import {selectAbove, selectBelow} from "./parts.js";
import {step, togglePlay} from "./player.js";
import {isRetiming, nudgeSelected} from "./retime.js";
import {refresh} from "./update.js";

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

/**
 * Whether Ctrl+Z belongs to a text box. A number that was typed and taken over, and not changed since, is a step of the
 * app's.
 */
function hasOwnUndo(target) {
	if (target.matches("input[type='number']")) {
		return target.value !== target.defaultValue;
	}
	return target.matches("textarea, input:not([type='checkbox'], [type='range'])");
}

/** Take Ctrl+Z to undo, and Ctrl+Y or Ctrl+Shift+Z to redo. Returns whether the key was taken. */
function takeHistoryKey({target, key, ctrlKey, shiftKey, altKey, metaKey}) {
	const letter = key.toLowerCase();
	const isRedo = letter === "y" ? !shiftKey : letter === "z" && shiftKey;
	if (!ctrlKey || altKey || metaKey || !(isRedo || (letter === "z" && !shiftKey)) || hasOwnUndo(target)) {
		return false;
	}
	if (historyReason(isRedo) === null) {
		(isRedo ? redo : undo)();
	}
	return true;
}

/** Take Shift+Down and Shift+Up to select the parts below and above. Returns whether the key was taken. */
function takeSelectionKey({target, key, ctrlKey, shiftKey, altKey, metaKey}) {
	const isBelow = key === "ArrowDown";
	if (!shiftKey || ctrlKey || altKey || metaKey || !(isBelow || key === "ArrowUp")) {
		return false;
	}
	if (target.matches("input, textarea, select")) {
		return false;
	}
	if ((isBelow ? belowReason : aboveReason)() === null) {
		(isBelow ? selectBelow : selectAbove)();
	}
	return true;
}

/**
 * Whether a key press asks for the page to be loaded again: F5 or Ctrl+R. With Shift, and F5 with Ctrl, which load
 * everything afresh, are left to the browser.
 */
function asksToReload({key, ctrlKey, shiftKey, altKey}) {
	if (shiftKey || altKey) {
		return false;
	}
	return ctrlKey ? key.toLowerCase() === "r" : key === "F5";
}

/** Start listening for keys on the whole page. */
export function listenForKeys() {
	// On the way down, before a menu or a field can keep the key to itself: the browser's own reload would lose work.
	document.addEventListener("keydown", (event) => {
		if (asksToReload(event)) {
			event.preventDefault();
			event.stopPropagation();
			refresh();
		}
	}, true);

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

		if (takeHistoryKey(event) || takeSelectionKey(event)) {
			event.preventDefault();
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

	// A button or picker used with the mouse gives the keyboard back, so Space still plays after a click. A window has its own
	// use for the keys, such as Enter on a folder that was clicked, and a picker used with the keys keeps them.
	let isByMouse = false;
	document.addEventListener("pointerdown", () => {
		isByMouse = true;
	}, true);
	document.addEventListener("keydown", () => {
		isByMouse = false;
	}, true);
	document.addEventListener("click", (event) => {
		if (event.detail > 0 && !isDialogOpen()) {
			event.target.closest("button")?.blur();
			// A list that this click has drawn again has given the keyboard to the new copy of one of its buttons.
			document.activeElement.closest("button[data-keep]")?.blur();
		}
	});
	document.addEventListener("change", (event) => {
		if (isByMouse && !isDialogOpen() && event.target.matches("select")) {
			event.target.blur();
		}
	});
}
