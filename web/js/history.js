// What Ctrl+Z takes back: changes of the selected parts, of a pose and of a new timing, none of which is applied yet, and
// where props were placed.
//
// The steps are found by watching the state, so whatever changes it, by mouse, number or menu, is a step by itself. A
// step is {before, after}, each with only the fields that it changed. They belong to the clip and version in view and
// end when these are left, as an unapplied pose and timing do. Where a prop sits has nothing to do with the clip, so those
// steps are given by what places it, as {place: {id, matrix}} on both sides, and stay for as long as the model is open.

import {fullFrame, poseWeight} from "./pose_rule.js";
import {putMatrix} from "./props.js";
import {activePose, activeRetime, clipKey, setState, state, toSourceFrame, watch} from "./state.js";
import {mapFrame} from "./time_map.js";

/**
 * The fields whose change is a step, and those that only go with one: the marked frames, which are forgotten or moved with
 * it, and the blends a new pose starts with.
 */
const OWN_FIELDS = ["parts", "pose", "retime"];
const FIELDS = [...OWN_FIELDS, "frames", "blends"];

/** The steps that can be taken back and those that can be brought again, the next one last. */
let done = [];
let undone = [];

/** The fields as they were after the last step, and the clip they belong to. */
let last = null;
let key = null;

/** Id of the model the steps belong to. */
let modelId = null;

/** How many times a longer change, such as a drag, was begun and not ended, and what waits for its end. */
let open = 0;
let waiting = [];

/** Whether changes are made now that are no steps. */
let silent = false;

/** The fields as they are now. */
function read() {
	return {
		parts: state.parts,
		pose: activePose(),
		retime: activeRetime(),
		frames: {range: state.range, wholeClip: state.wholeClip},
		blends: state.blends,
	};
}

/** Whether a step is about where a prop sits that is still there. */
const isPlace = ({before: {place}}) => place !== undefined && state.props.some((prop) => prop.id === place.id);

/** Whether two values of a field are the same. */
const isSame = (one, two) => JSON.stringify(one) === JSON.stringify(two);

/** Keep what has changed since the last look as a step, unless it is no step or is still going on. */
function look() {
	if (key !== clipKey()) {
		key = clipKey();
		last = read();
		const isSameModel = modelId === (state.model?.id ?? null);
		modelId = state.model?.id ?? null;
		done = isSameModel ? done.filter(isPlace) : [];
		undone = isSameModel ? undone.filter(isPlace) : [];
		return;
	}
	if (open > 0) {
		return;
	}
	const now = read();
	const changed = FIELDS.filter((name) => !isSame(now[name], last[name]));
	if (!silent && changed.some((name) => OWN_FIELDS.includes(name))) {
		const pick = (fields) => Object.fromEntries(changed.map((name) => [name, fields[name]]));
		done.push({before: pick(last), after: pick(now)});
		undone = [];
	}
	last = now;
}

/** Keep as a step that a prop was put from one place on its bone to another, each given as its matrix. */
export function addPlaceStep(id, before, after) {
	done.push({before: {place: {id, matrix: before}}, after: {place: {id, matrix: after}}});
	undone = [];
}

/** Forget the steps of props that are gone. */
function dropGone() {
	const isKept = (step) => step.before.place === undefined || isPlace(step);
	done = done.filter(isKept);
	undone = undone.filter(isKept);
}

/** Begin a change that goes on for a while, such as a drag. All of it up to endStep is one step. */
export function beginStep() {
	open += 1;
}

/** End a change begun with beginStep. */
export function endStep() {
	open -= 1;
	look();
	if (open === 0) {
		waiting.splice(0).forEach((go) => go());
	}
}

/** Whether a change such as a drag is going on. What it works on must not be changed under it. */
export function isStepOpen() {
	return open > 0;
}

/** Wait until no drag is going on. */
export function stepEnded() {
	return open === 0 ? Promise.resolve() : new Promise((resolve) => {
		waiting.push(resolve);
	});
}

/** Do something that changes the state several times as one step. Returns what it returns. */
export function asOneStep(run) {
	beginStep();
	try {
		return run();
	}
	finally {
		endStep();
	}
}

/** Change the state without making a step, for what the app does by itself. */
export function withoutStep(run) {
	silent = true;
	try {
		run();
	}
	finally {
		silent = false;
	}
}

/** The step that undo takes back, or redo brings again; undefined when there is none. */
export function nextStep(isRedo) {
	return (isRedo ? undone : done).at(-1);
}

/**
 * Put the fields of a step back to `fields`, from `left`, which the step had made of them. Marked frames and blends that
 * were changed again since are left as they are, because that was no step and could not be brought back. A new timing moves
 * the frames, so the clock and a marked section stay on the motion they were on. A pose is shown where it is made.
 */
function restore(fields, left) {
	if (fields.place) {
		putMatrix(fields.place.id, fields.place.matrix);
		return;
	}
	const now = read();
	const {frames, blends, ...patch} = fields;
	if (frames && isSame(now.frames, left.frames)) {
		Object.assign(patch, frames);
	}
	if (blends && isSame(now.blends, left.blends)) {
		patch.blends = blends;
	}
	if ("parts" in fields) {
		// A mesh colored from the Model tab would hide them.
		patch.tintMesh = null;
	}
	if ("retime" in fields) {
		const land = (frame) => {
			const source = toSourceFrame(frame);
			return Math.round(fields.retime ? mapFrame(fields.retime.points, source) : source);
		};
		patch.time = land(state.time * state.fps) / state.fps;
		if (!("range" in patch)) {
			patch.range = state.range?.map(land) ?? null;
		}
	}
	const {span} = fields.pose ?? left.pose ?? {};
	const clock = toSourceFrame(state.time * state.fps);
	if (span && poseWeight(span, clock) !== 1) {
		patch.time = Math.round(fullFrame(span, clock)) / state.fps;
	}
	setState(patch);
}

/** Take the last step back, or bring back the one taken back last. Nothing happens without one, or during a drag. */
function go(isRedo) {
	const step = nextStep(isRedo);
	if (!step || open > 0) {
		return;
	}
	(isRedo ? undone : done).pop();
	(isRedo ? done : undone).push(step);
	withoutStep(() => (isRedo ? restore(step.after, step.before) : restore(step.before, step.after)));
}

/** Take the last step back. */
export function undo() {
	go(false);
}

/** Bring back the step that was taken back last. */
export function redo() {
	go(true);
}

/** Start keeping steps. */
export function keepHistory() {
	look();
	watch(["model", "version", "clipName", ...OWN_FIELDS, "range", "wholeClip", "blends"], look);
	watch(["props"], dropGone);
}
