// The row of one number in the small panels over the view: its name in the color of its axis, − and +, and its unit.

import {setAllOff} from "./controls.js";
import {el, fillField, tip} from "./dom.js";
import {state} from "./state.js";

/** How far one press of − or + goes, by what the handle does: degrees and centimeters. */
export const STEPS = {turn: 5, move: 1};
const UNITS = {turn: "°", move: "cm"};

/** Centimeters in one of the model's units. */
export const centimeters = () => (state.rig?.scale ?? 1) * 100;

/** Whether a field holds something the person has typed and not finished. */
export function isBeingTyped(input) {
	return document.activeElement === input && input.value !== input.defaultValue;
}

/**
 * Which way the numbers of one axis run: 1 as what the prop or bone hangs on counts, or -1 against it. Under a mirrored
 * parent the handle's X arrow points against the parent's own X, and a number follows the arrow.
 */
const sign = (mode, axis) => (mode === "move" && axis === "x" && state.rig?.mirrored ? -1 : 1);

/**
 * Build the row. `mode` is "turn" or "move", `axis` is x, y or z, and `tipName` names the description. `read` gives the
 * number as it is now, `write` takes one that was typed, and `nudge` gets how far − or + goes. All three are in the
 * parent's axes for a move. Returns the element and `draw`, which shows the row or not and turns it off with a reason or
 * on with null.
 */
export function buildAxisNumber({mode, axis, label, tipName, read, write, nudge}) {
	const input = el("input", {type: "number", step: "any", "aria-label": label});
	const down = el("button", {textContent: "−", "aria-label": `${label} less`});
	const up = el("button", {textContent: "+", "aria-label": `${label} more`});
	input.onchange = () => {
		if (Number.isFinite(input.valueAsNumber)) {
			fillField(input, input.value);
			write(sign(mode, axis) * input.valueAsNumber);
		}
	};
	down.onclick = () => nudge(-sign(mode, axis) * STEPS[mode]);
	up.onclick = () => nudge(sign(mode, axis) * STEPS[mode]);
	const root = el(
		"div",
		{className: `pose-number axis-${axis}`, dataset: tip(tipName)},
		el("span", {textContent: label}),
		down,
		input,
		up,
		el("span", {className: "dim", textContent: UNITS[mode]}),
	);

	/** Show the number as it is now. A field that is being typed in is left alone. */
	function draw(isShown, reason) {
		root.hidden = !isShown;
		setAllOff([down, input, up], reason);
		if (isShown && !isBeingTyped(input)) {
			fillField(input, Number((sign(mode, axis) * read()).toFixed(1)));
		}
	}
	return {root, draw};
}
