// The Faults tab: what the checker found on the selected clip.

import {el, formatFrames, formatValue, setOff, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {faultMenu} from "./menus.js";
import {describeParts} from "./parts.js";
import {seekClipFrame} from "./player.js";
import {clipFaults, namesPart, setState, state, watch} from "./state.js";
import {OFF} from "./tips_text.js";

/** Write a fault's measured value and its limit, or null when its text says them or the checker gave neither. */
export function faultMeasure(fault) {
	if (fault.text.includes("limit")) {
		return null;
	}

	const parts = [];
	if (fault.value !== undefined && fault.value !== null) {
		parts.push(formatValue(fault.value));
	}
	if (fault.limit !== undefined && fault.limit !== null) {
		parts.push(`limit ${formatValue(fault.limit)}`);
	}
	return parts.length > 0 ? parts.join(" / ") : null;
}

/** Line for a clip without faults to list. */
function emptyText() {
	if (state.faults === null) {
		return "";
	}
	if (!(state.clipName in state.faults.clips)) {
		return "Not checked yet";
	}
	return state.faultFilter ? "No faults on these parts" : "No faults";
}

/** Build one fault. `onPick` gets its first frame when it is pressed; a fault of the whole clip has no frames. */
export function buildFault(fault, onPick) {
	const measure = faultMeasure(fault);
	const frames = fault.frames ? `Frames ${formatFrames(...fault.frames)}` : "";
	const button = el(
		"button",
		{className: "row fault-row", dataset: tip(fault.reason ? "fault_accepted" : "fault_row")},
		el("span", {className: "row-head"}, el("b", {textContent: fault.check}), frames),
		el("span", {textContent: fault.text}),
		measure && el("span", {className: "dim", textContent: measure}),
		fault.reason && el("span", {className: "dim", textContent: fault.reason}),
	);
	setOff(button, fault.frames === null ? OFF.fault_whole_clip : null);
	setMenu(button, () => faultMenu(fault));
	button.onclick = () => onPick(fault.frames[0]);
	return button;
}

/** Build the line that says only some faults are listed, with the button that lists them all again. */
function buildFilterNote() {
	const all = el("button", {textContent: "Show all", dataset: tip("faults_all")});
	all.onclick = () => setState({faultFilter: false});
	return el("div", {className: "fault-filter"}, el("span", {textContent: `Only ${describeParts(state.parts)}`}), all);
}

/** Build the Faults tab. */
export function buildFaults(root) {
	watch(["clipName", "faults", "faultFilter", "parts"], () => {
		const wanted = (fault) => !state.faultFilter || namesPart(fault);
		const faults = clipFaults().filter(wanted);
		root.replaceChildren(...faults.map((fault) => buildFault(fault, seekClipFrame)));
		if (faults.length === 0) {
			root.append(el("p", {className: "empty", textContent: emptyText()}));
		}

		if (state.faultFilter) {
			root.prepend(buildFilterNote());
		}

		const accepted = (state.faults?.accepted[state.clipName] ?? []).filter(wanted);
		if (accepted.length > 0) {
			const heading = el("h2", {textContent: "Accepted"});
			const rows = accepted.map((fault) => buildFault(fault, seekClipFrame));
			root.append(el("section", {className: "accepted"}, heading, ...rows));
		}
	});
}
