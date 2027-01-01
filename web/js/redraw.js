// Drawing controls again without taking them from under the person: not between a press and its click, which the browser
// would then drop, and with the keyboard left on the control that had it.

/** Whether a mouse button, a pen or a finger is down now. */
let isDown = false;

/** What waits for it to be let go. */
const waiting = new Set();

/** Do what has waited. The click that a press ends with has been handled by then. */
function release() {
	isDown = false;
	setTimeout(() => {
		const runs = [...waiting];
		waiting.clear();
		runs.forEach((run) => run());
	});
}

addEventListener("pointerdown", () => {
	isDown = true;
}, true);
addEventListener("pointerup", release, true);
addEventListener("pointercancel", release, true);
// A release can go to something that is not the page, such as a list the system draws. The pointer then moves with
// nothing held down, and that ends the press as well.
addEventListener("pointermove", (event) => {
	if (isDown && event.buttons === 0) {
		release();
	}
}, true);

/** Draw with `run` now, or once what is pressed is let go. The same function waits only once. */
export function afterPress(run) {
	if (isDown) {
		waiting.add(run);
	}
	else {
		run();
	}
}

/**
 * Draw with `run`, which replaces what is in `root`, and give the keyboard back to the control that had it. Controls are
 * told apart by their data-keep.
 */
export function keepFocus(root, run) {
	const key = root.contains(document.activeElement) ? document.activeElement.dataset.keep : undefined;
	run();
	if (key !== undefined) {
		root.querySelector(`[data-keep="${CSS.escape(key)}"]`)?.focus({preventScroll: true});
	}
}
