// Retiming a clip by hand: moving its beats, its end or the edges of a range, seeing it at once, and applying it.

import {sendEdit} from "./api.js";
import {asOneStep} from "./history.js";
import {waitForJob} from "./jobs.js";
import {retimeReason} from "./off.js";
import {
	activeRetime,
	clipKey,
	currentFrame,
	lastFrame,
	ownClip,
	setState,
	shownClip,
	state,
	toClockFrame,
	toSourceFrame,
	watch,
} from "./state.js";
import {addPoint, mapFrame, movePoint, simplify, unmapFrame} from "./time_map.js";

/** Whether beats can be dragged now. */
export function isRetiming() {
	return state.retiming && retimeReason() === null;
}

/** Turn retiming on and take hold of a beat, given by its old frame. */
export function takeHold(from) {
	setState({retiming: true, selected: from});
}

/** Whether a frame of the original clip can be moved: a whole one after the first and up to the end. */
export function isMovable(frame) {
	return Number.isInteger(frame) && frame > 0 && frame <= ownClip().frames;
}

/** Old frames that can always be moved: the clip's beats and its end. Frame 0 is with them but stays put. */
function fixedFrames() {
	const clip = ownClip();
	const beats = clip.beats.map((beat) => beat.frame).filter(isMovable);
	return [...new Set([0, ...beats, clip.frames])].sort((first, second) => first - second);
}

/** The time map in use, with a pair for everything that can be moved. */
function currentPoints() {
	return activeRetime()?.points ?? fixedFrames().map((frame) => [frame, frame]);
}

/** Pairs that are no beat and so need a grip of their own: the end, and points held by an earlier range. */
export function gripPoints() {
	const beats = new Set(ownClip().beats.map((beat) => beat.frame));
	return currentPoints().filter(([from]) => from > 0 && (from === ownClip().frames || !beats.has(from)));
}

/**
 * The selected clip as it plays now: beats, hit windows, first hit and length follow the new timing. Each beat also
 * has `source`, its frame in the original clip. Undefined when neither version has the clip.
 */
export function previewClip() {
	const clip = shownClip();
	if (!clip || clip !== ownClip()) {
		return clip && {...clip, beats: clip.beats.map((beat) => ({...beat, source: beat.frame}))};
	}
	const beats = clip.beats.map((beat) => {
		const frame = toClockFrame(beat.frame);
		return {...beat, source: beat.frame, frame, time: frame / state.fps};
	});
	return {
		...clip,
		beats,
		frames: Math.round(toClockFrame(clip.frames)),
		hit_windows: clip.hit_windows.map((span) => span.map((frame) => Math.round(toClockFrame(frame)))),
		first_hit: clip.first_hit === null ? null : toClockFrame(clip.first_hit * state.fps) / state.fps,
	};
}

/** Put a time map in use. One that moves nothing is dropped. The clock and the range stay inside the clip. */
function usePoints(points, dragged) {
	const changes = simplify(points).length > 1;
	setState({retime: changes ? {key: clipKey(), points, dragged} : null});
	if (state.time > lastFrame() / state.fps) {
		setState({time: lastFrame() / state.fps});
	}
}

/**
 * Take hold of a point, given by its old frame, or of an edge of the range (0 or 1). Returns what moveGrabbed needs,
 * or null when there is nothing to move there.
 */
export function grab({from = null, edge = null}) {
	let points = currentPoints();
	let grabbed = from;
	if (edge !== null) {
		// Both edges get a point, so the one that is not dragged holds its place.
		const other = addPoint(points, state.range[1 - edge]);
		const own = addPoint(other.points, state.range[edge]);
		points = own.points;
		grabbed = own.from;
	}
	else if (!points.some(([old]) => old === from)) {
		const added = addPoint(points, Math.round(mapFrame(points, from)));
		points = added.points;
		grabbed = added.from;
	}
	if (!grabbed) {
		return null;
	}

	setState({selected: grabbed});
	const range = state.range?.map((frame) => unmapFrame(points, frame)) ?? null;
	return {points, from: grabbed, start: mapFrame(points, grabbed), range, dragged: activeRetime()?.dragged ?? []};
}

/** Move what was grabbed by a number of frames from where it was. With `ripple` everything after it moves along. */
export function moveGrabbed(grabbed, distance, ripple) {
	const points = movePoint(grabbed.points, grabbed.from, grabbed.start + distance, ripple);
	usePoints(points, [...new Set([...grabbed.dragged, grabbed.from])]);
	if (grabbed.range) {
		const range = grabbed.range.map((frame) => Math.round(mapFrame(points, frame)));
		if (range.some((frame, index) => frame !== state.range[index])) {
			setState({range});
		}
	}
}

/** Finish a move: points that hold nothing in place any more are dropped, beats and the selected point stay. */
export function letGo() {
	const retime = activeRetime();
	if (retime) {
		const kept = new Set([...fixedFrames(), state.selected]);
		usePoints(simplify(retime.points, (from) => kept.has(from)), retime.dragged);
	}
}

/** Move the selected point by whole frames. Returns whether there was one to move. */
export function nudgeSelected(frames, ripple) {
	if (!isRetiming() || state.selected === null) {
		return false;
	}
	const grabbed = grab({from: state.selected});
	if (grabbed) {
		asOneStep(() => {
			moveGrabbed(grabbed, frames, ripple);
			letGo();
		});
	}
	return true;
}

/** Put the original timing back, staying on the pose in view. */
export function discardRetime() {
	const time = Math.round(toSourceFrame(currentFrame())) / state.fps;
	const range = state.range?.map((frame) => Math.round(toSourceFrame(frame))) ?? null;
	setState({retime: null, selected: null, time, range});
}

/** Send the new timing to the server and wait until its job has ended and the page has taken in what came of it. */
export async function applyRetime() {
	const anchors = simplify(activeRetime().points);
	const fields = {version: state.version, clip: state.clipName, kind: "retime", anchors};
	const {job} = await sendEdit(state.model.id, fields);
	await waitForJob(job);
}

/** Say in one line what the new timing moved, such as "Wind-up 15 to 17; first hit 18 to 20". */
export function describeRetime() {
	const clip = ownClip();
	const {points, dragged} = activeRetime();
	const firstHit = clip.first_hit === null ? null : Math.round(clip.first_hit * state.fps);

	/** Write one move, or null when the frame is where it was. */
	function describe(name, frame, unit = "") {
		const to = Math.round(mapFrame(points, frame));
		return to === frame ? null : `${name} ${frame} to ${to}${unit}`;
	}

	/** Write the move of a beat under its own label, or of a frame between beats. */
	function describePoint(frame) {
		const label = clip.beats.find((beat) => beat.frame === frame)?.label.replaceAll("_", " ");
		return describe(label ?? "frame", frame);
	}

	const named = new Set([firstHit, clip.frames]);
	const byHand = dragged.filter((frame) => !named.has(frame)).sort((first, second) => first - second);
	const parts = [
		...byHand.map(describePoint),
		firstHit === null ? null : describe("first hit", firstHit),
		describe("clip", clip.frames, " frames"),
	].filter(Boolean);
	// Moves that undo each other can leave only beats that went along.
	const line = (parts.length > 0 ? parts : points.map(([from]) => describePoint(from)).filter(Boolean)).join("; ");
	return line.charAt(0).toUpperCase() + line.slice(1);
}

/** Drop a new timing or pose that was not applied when the clip, the version or the model is left. */
export function dropEditsOnLeave() {
	let key = clipKey();
	watch(["model", "version", "clipName"], () => {
		if (key !== clipKey()) {
			key = clipKey();
			setState({retime: null, selected: null, pose: null});
		}
	});
}
