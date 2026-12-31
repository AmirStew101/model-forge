// The small panel over the view while posing: the handle's mode, the same change as numbers, and where it applies.

import {Vector3} from "three";
import {el, setOff, setPressed, tip} from "./dom.js";
import {floatPanel} from "./floating.js";
import {describeParts} from "./parts.js";
import {
	activeBone,
	boneChange,
	isPosing,
	resetPosed,
	setBlend,
	setMove,
	setSpanMode,
	setTurnNumbers,
	spanMode,
	turnNumbers,
} from "./pose.js";
import {activePose, setState, state, watch} from "./state.js";
import {OFF} from "./tips_text.js";

/** The three numbers of each mode: a name, the axis whose color it has, the label and the description. */
const NUMBERS = {
	turn: [["twist", "y", "Twist", "pose_twist"], ["bend", "x", "Bend", "pose_bend"], ["side", "z", "Side", "pose_side"]],
	move: [["x", "x", "X", "pose_move_axis"], ["y", "y", "Y", "pose_move_axis"], ["z", "z", "Z", "pose_move_axis"]],
};

/** How far one press of a − or + button goes: degrees and centimeters. */
const STEPS = {turn: 5, move: 1};
const UNITS = {turn: "°", move: "cm"};

/** Where a pose can apply, with the descriptions. */
const SPANS = [
	["frame", "This frame", "pose_frame"],
	["range", "The section", "pose_section"],
	["clip", "The whole clip", "pose_clip"],
];

/** Longest blend the server takes, in frames. */
const LONGEST_BLEND = 1000;

/** Centimeters in one of the model's units. */
const centimeters = () => (state.rig?.scale ?? 1) * 100;

/** The numbers of the active bone in a mode, by name. */
function readNumbers(mode) {
	if (mode === "turn") {
		return turnNumbers();
	}
	const {x, y, z} = boneChange(activeBone()).move.multiplyScalar(centimeters());
	return {x, y, z};
}

/** Change one number of the active bone. */
function writeNumber(mode, name, value) {
	const numbers = {...readNumbers(mode), [name]: value};
	if (mode === "turn") {
		setTurnNumbers(numbers);
	}
	else {
		setMove(new Vector3(numbers.x, numbers.y, numbers.z).divideScalar(centimeters()));
	}
}

/** Build the row of one number, with a button to go down and one to go up. Returns the element and `draw`. */
function buildNumber(mode, [name, axis, label, tipName]) {
	const input = el("input", {type: "number", step: 1, "aria-label": label});
	const down = el("button", {textContent: "−", "aria-label": `${label} less`});
	const up = el("button", {textContent: "+", "aria-label": `${label} more`});
	const nudge = (direction) => writeNumber(mode, name, readNumbers(mode)[name] + direction * STEPS[mode]);
	input.onchange = () => {
		if (Number.isFinite(input.valueAsNumber)) {
			writeNumber(mode, name, input.valueAsNumber);
		}
	};
	down.onclick = () => nudge(-1);
	up.onclick = () => nudge(1);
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
	function draw() {
		root.hidden = state.poseMode !== mode;
		if (!root.hidden && document.activeElement !== input) {
			input.value = String(Number(readNumbers(mode)[name].toFixed(1)));
		}
	}
	return {root, draw};
}

/** Build the choice of frames the pose applies to, with the blend. Returns the element and `draw`. */
function buildSpan() {
	const buttons = SPANS.map(([mode, label, tipName]) => {
		const button = el("button", {textContent: label, dataset: tip(tipName)});
		button.onclick = () => setSpanMode(mode);
		return button;
	});
	const blend = el("input", {type: "number", min: 0, max: LONGEST_BLEND, step: 1});
	const blendRow = el("label", {className: "pose-blend", dataset: tip("pose_blend")}, "Blend", blend, "frames");
	blend.onchange = () => {
		if (Number.isFinite(blend.valueAsNumber)) {
			setBlend(Math.min(LONGEST_BLEND, Math.max(0, Math.round(blend.valueAsNumber))));
		}
	};

	/** Show which frames are meant. */
	function draw() {
		const mode = spanMode();
		buttons.forEach((button, index) => setPressed(button, SPANS[index][0] === mode));
		setOff(buttons[1], state.range === null && mode !== "range" ? OFF.no_section : null);
		blendRow.hidden = mode === "clip";
		if (mode !== "clip" && document.activeElement !== blend) {
			blend.value = String(activePose()?.span.blend ?? state.blends[mode]);
		}
	}
	const group = el("div", {className: "segments", role: "group", "aria-label": "Applies to"}, ...buttons);
	return {root: el("div", {className: "pose-span"}, group, blendRow), draw};
}

/** Build the panel. It shows only while bones can be posed. Returns what puts it in a free place, see floating.js. */
export function buildPosePanel(root) {
	const title = el("b");
	const turn = el("button", {textContent: "Turn", dataset: tip("pose_turn"), onclick: () => setState({poseMode: "turn"})});
	const move = el("button", {textContent: "Move", dataset: tip("pose_move"), onclick: () => setState({poseMode: "move"})});
	const reset = el("button", {className: "quiet", textContent: "Undo these bones", dataset: tip("pose_reset")});
	reset.onclick = resetPosed;
	const numbers = Object.entries(NUMBERS).flatMap(([mode, rows]) => rows.map((row) => buildNumber(mode, row)));
	const span = buildSpan();
	const modes = el("div", {className: "segments"}, turn, move);
	const head = el("div", {className: "pose-head", dataset: tip("pose_bones")}, title, modes);
	const settle = floatPanel(root, "pose", head);
	root.append(
		head,
		...numbers.map((row) => row.root),
		span.root,
		reset,
	);

	/** Show the panel as things are now. */
	function draw() {
		root.hidden = !isPosing();
		if (root.hidden) {
			return;
		}
		// The bone with the handle comes first.
		title.textContent = describeParts([...state.parts].reverse(), 2);
		setPressed(turn, state.poseMode === "turn");
		setPressed(move, state.poseMode === "move");
		numbers.forEach((row) => row.draw());
		span.draw();
		const touched = state.parts.some((name) => activePose()?.changes[name]);
		setOff(reset, touched ? null : OFF.not_posed);
		settle();
	}

	watch(
		["posing", "poseMode", "pose", "parts", "blends", "range", "wholeClip", "clipName", "version", "model", "jobs",
			"pending", "retime", "rig"],
		draw,
	);
	draw();
	return settle;
}
