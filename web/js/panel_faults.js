// The Faults tab: what the checker found on the selected clip, and apart from it what is ignored.

import {el, formatFrames, formatValue, setOff, tip} from "./dom.js";
import {pickFault, setIgnored, unpickFault} from "./faults.js";
import {framesText, limitText, measureName, pastText, valueAt, valueText} from "./fault_words.js";
import {showFix} from "./fix_dialog.js";
import {setMenu} from "./menu.js";
import {faultMenu} from "./menus.js";
import {fixReason} from "./off.js";
import {describeParts} from "./parts.js";
import {afterPress, keepFocus} from "./redraw.js";
import {
	clipFaults,
	guarded,
	namesPart,
	pickedFault,
	setState,
	state,
	toSourceFrame,
	watch,
} from "./state.js";
import {OFF} from "./tips_text.js";

/** The buttons that fix a fault, with the fault of each, to turn them on and off without drawing the list again. */
const fixes = new Map();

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

/** Build one fault. `onPick` gets it when it is pressed, and `onMenuPick` when its menu picks it. */
export function buildFault(fault, onPick, onMenuPick = onPick) {
	const measure = faultMeasure(fault);
	const frames = fault.frames ? `Frames ${formatFrames(...fault.frames)}` : "";
	const button = el(
		"button",
		{className: "row fault-row", dataset: tip(fault.reason ? "fault_accepted" : "fault_row")},
		el("span", {className: "row-head"}, el("b", {textContent: fault.check}), frames),
		el("span", {textContent: fault.text}),
		measure && el("span", {className: "dim", textContent: measure}),
		fault.reason && el("span", {className: "dim", textContent: `Allowed by the checker config: ${fault.reason}`}),
	);
	setMenu(button, () => faultMenu(fault, onMenuPick));
	button.onclick = () => onPick(fault);
	return button;
}

/** Build the card of the picked fault: what is measured, its value, its limit and its frames. */
function buildCard(fault) {
	const hasValue = typeof fault.value === "number" && Boolean(fault.unit || fault.range);
	const rows = [
		["fault_measured", "Measured", measureName(fault)],
		fault.parts?.length > 0 && ["fault_parts", "On", describeParts(fault.parts)],
		hasValue && ["fault_value", "Worst", valueText(fault, fault.value)],
		["fault_limit", "Allowed", limitText(fault)],
		hasValue && ["fault_past", "Past it", pastText(fault, fault.value)],
		["fault_frames", "Frames", framesText(fault)],
	].filter((row) => row && row[2] !== null);
	const list = el("dl", {className: "fault-card"}, ...rows.flatMap(([name, term, text]) => [
		el("dt", {textContent: term, dataset: tip(name)}),
		el("dd", {textContent: text}),
	]));
	if (hasValue && fault.series) {
		const now = el("dd", {className: "fault-now"});
		list.append(el("dt", {textContent: "Now", dataset: tip("fault_now")}), now);
		drawNow(now, fault);
	}
	return list;
}

/** Write what the picked fault measures at the frame showing, in the color of a fault while it is past the limit. */
function drawNow(element, fault) {
	const value = valueAt(fault, toSourceFrame(state.time * state.fps));
	const past = pastText(fault, value);
	element.textContent = [valueText(fault, value), past].filter(Boolean).join(", ");
	element.classList.toggle("past", past !== null);
}

/** Build a button under a fault that does something on the server, and is off while it does. */
function buildAction(name, text, run) {
	const button = el("button", {textContent: text, dataset: tip(name)});
	button.onclick = async () => {
		setOff(button, OFF.busy);
		await guarded(run);
		setOff(button, null);
	};
	return button;
}

/** Build a fault of the list with its buttons and, while it is picked, its card. `group` is "clips", "ignored" or "accepted". */
function buildEntry(fault, group) {
	const isPicked = pickedFault() === fault;
	const row = buildFault(fault, () => (isPicked ? unpickFault() : pickFault(fault)), pickFault);
	row.setAttribute("aria-current", String(isPicked));
	/** Name a control of this fault, so that the keyboard stays on it when the list is drawn again. */
	const keep = (control, name) => {
		// Faults of two clips can have the same id.
		control.dataset.keep = `${state.clipName} ${fault.id} ${name}`;
		return control;
	};
	keep(row, "row");
	const buttons = el("div", {className: "fault-buttons"});
	if (group === "clips") {
		buttons.append(keep(buildAction("fault_ignore", "Ignore", () => setIgnored(fault, true)), "ignore"));
		if (fault.fix) {
			const fix = el("button", {textContent: "Fix…", dataset: tip("fault_fix")});
			setOff(fix, fixReason(fault));
			fix.onclick = () => showFix(fault);
			fixes.set(fix, fault);
			buttons.append(keep(fix, "fix"));
		}
	}
	else if (group === "ignored") {
		buttons.append(keep(buildAction("fault_unignore", "Unignore", () => setIgnored(fault, false)), "unignore"));
	}
	return el("div", {className: "fault-entry"}, row, isPicked ? buildCard(fault) : null, buttons);
}

/** Build the line that says only some faults are listed, with the button that lists them all again. */
function buildFilterNote() {
	const all = el("button", {textContent: "Show all", dataset: {...tip("faults_all"), keep: "all"}});
	all.onclick = () => setState({faultFilter: false});
	return el("div", {className: "fault-filter"}, el("span", {textContent: `Only ${describeParts(state.parts)}`}), all);
}

/** Build the Faults tab. */
export function buildFaults(root) {
	/** Whether the ignored faults are open, so that they stay so when the list is drawn again. */
	let isOpen = false;

	/** Build the section of what is ignored, by the user or by the config, or null when nothing is. */
	function buildIgnored(wanted) {
		const groups = ["ignored", "accepted"].map((group) => [group, (state.faults?.[group]?.[state.clipName] ?? []).filter(wanted)]);
		const entries = groups.flatMap(([group, faults]) => faults.map((fault) => buildEntry(fault, group)));
		if (entries.length === 0) {
			return null;
		}
		const dataset = {...tip("faults_ignored"), keep: "ignored"};
		const heading = el("summary", {textContent: `Ignored ${entries.length}`, dataset});
		return el("details", {className: "ignored", open: isOpen}, heading, ...entries);
	}

	/** Draw the list again. */
	function draw() {
		const wanted = (fault) => !state.faultFilter || namesPart(fault);
		const faults = clipFaults().filter(wanted);
		// Read just before the list goes: the press that opened it may be the one that this drawing has waited for.
		isOpen = root.querySelector(".ignored")?.open ?? isOpen;
		keepFocus(root, () => {
			fixes.clear();
			root.replaceChildren(...[
				state.faultFilter ? buildFilterNote() : null,
				...faults.map((fault) => buildEntry(fault, "clips")),
				faults.length === 0 ? el("p", {className: "empty", textContent: emptyText()}) : null,
				buildIgnored(wanted),
			].filter(Boolean));
		});
	}

	watch(["clipName", "faults", "faultFilter", "faultId"], () => afterPress(draw));
	watch(["parts"], () => {
		// The list names parts only while it is kept to those selected.
		if (state.faultFilter) {
			afterPress(draw);
		}
	});
	watch(["model", "version", "jobs", "pending", "applying", "setup", "pose", "retime"], () => {
		fixes.forEach((fault, button) => setOff(button, fixReason(fault)));
	});
	watch(["time", "retime"], () => {
		const now = root.querySelector(".fault-now");
		// A list that waits for a press to end may still show the card of a fault that is picked no more.
		const fault = pickedFault();
		if (now && fault) {
			drawNow(now, fault);
		}
	});
}
