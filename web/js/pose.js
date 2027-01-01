// Posing by hand: turning and moving the selected bones, seeing it at once, and applying it.

import {Euler, Quaternion, Vector3} from "three";
import {sendEdit} from "./api.js";
import {waitForJob} from "./jobs.js";
import {poseReason} from "./off.js";
import {describeParts, mainPart, topParts} from "./parts.js";
import {seekClipFrame} from "./player.js";
import {fullFrame, poseWeight} from "./pose_rule.js";
import {canTurnAsOne, moveAsOne} from "./pose_unit.js";
import {activePose, clipKey, currentFrame, setState, state, toSourceFrame} from "./state.js";
import {OFF} from "./tips_text.js";

/** Order in which the three turns shown as numbers are put together. */
const TURN_ORDER = "YXZ";

/** Smallest turn and move that count, in radians and in the model's units. */
const LEAST_TURN = 1e-5;
const LEAST_MOVE = 1e-6;

/** How much of a turn has to be about one axis for the summary to name it after that axis. */
const NAMED_SHARE = 0.999;

/** Gives where parts stand now, as {name: place}, see placeOf. Set by the view, which has the model. */
let readPlaces = null;

/** Set where the places of the parts come from. */
export function setPlaces(read) {
	readPlaces = read;
}

/** Whether the selected bones can be posed now. */
export function isPosing() {
	return state.posing && poseReason() === null;
}

/** The bone that carries the handle and the numbers, and that the other selected ones keep their places to. */
export function activeBone() {
	return mainPart();
}

/**
 * Why the selected bones cannot be turned, or null. Under parents that are scaled more one way than another there is no
 * turn of each that keeps separate parts together. Moving them still works, and so does turning one part.
 */
export function turnReason() {
	const tops = isPosing() ? topParts() : [];
	return tops.length > 1 && !canTurnAsOne(readPlaces(tops)) ? OFF.uneven_scale : null;
}

/** What has been done to a bone so far, as {turn: Quaternion, move: Vector3}. */
export function boneChange(name) {
	const {rotation = [0, 0, 0, 1], translation = [0, 0, 0]} = activePose()?.changes[name] ?? {};
	return {turn: new Quaternion(...rotation), move: new Vector3(...translation)};
}

/** Where a new pose applies: what is set in the panel, or else what the selection says. */
export function spanMode() {
	const pose = activePose();
	if (pose) {
		return pose.span.mode;
	}
	if (state.wholeClip) {
		return "clip";
	}
	return state.range ? "range" : "frame";
}

/** The frames a mode means now, as the server takes them. */
function makeSpan(mode) {
	if (mode === "clip") {
		return {mode, blend: 0};
	}
	const blend = state.blends[mode];
	if (mode === "range") {
		const [start, end] = state.range.map((frame) => Math.round(toSourceFrame(frame)));
		return {mode, start, end, blend};
	}
	return {mode, frame: Math.round(toSourceFrame(currentFrame())), blend};
}

/** Apply the pose to other frames: "frame" is the one showing, "range" the marked section, "clip" all of it. */
export function setSpanMode(mode) {
	const pose = activePose();
	if (pose) {
		setState({pose: {...pose, span: makeSpan(mode)}});
	}
	else if (mode === "range") {
		setState({wholeClip: false});
	}
	else {
		setState({range: null, wholeClip: mode === "clip"});
	}
}

/** Change over how many frames the pose fades in and out. */
export function setBlend(blend) {
	const pose = activePose();
	const blends = {...state.blends, [spanMode()]: blend};
	setState(pose ? {blends, pose: {...pose, span: {...pose.span, blend}}} : {blends});
}

/** Go to where the pose shows in full, or will once there is one, so that a change is seen as it is made. */
export function enterSpan() {
	const span = activePose()?.span ?? makeSpan(spanMode());
	if (poseWeight(span, toSourceFrame(state.time * state.fps)) === 1) {
		return;
	}
	seekClipFrame(fullFrame(span, toSourceFrame(currentFrame())));
}

/** Put changes in use, by bone. Those that do nothing are left out, and a pose without any is dropped. */
function useChanges(changes) {
	const kept = {};
	for (const [name, {turn, move}] of Object.entries(changes)) {
		const entry = {};
		if (turn.angleTo(new Quaternion()) > LEAST_TURN) {
			entry.rotation = turn.normalize().toArray();
		}
		if (move.length() > LEAST_MOVE) {
			entry.translation = move.toArray();
		}
		if (Object.keys(entry).length > 0) {
			kept[name] = entry;
		}
	}
	const span = activePose()?.span ?? makeSpan(spanMode());
	setState({pose: Object.keys(kept).length > 0 ? {key: clipKey(), changes: kept, span} : null});
}

/**
 * What every bone has been changed by now, where the selection's top ones stand and which of them leads, for changePosed to
 * start from.
 */
export function snapshot() {
	const tops = topParts();
	const names = [...new Set([...Object.keys(activePose()?.changes ?? {}), ...tops])];
	const changes = Object.fromEntries(names.map((name) => [name, boneChange(name)]));
	return {changes, places: readPlaces(tops), main: activeBone()};
}

/**
 * Turn and move the selected bones as one further than they were in a snapshot: `turn` in the active bone's own axes,
 * `move` in its parent's. Only the top ones are changed, and they carry the rest.
 */
export function changePosed(from, further) {
	const changes = {...from.changes};
	for (const [name, {turn, move}] of Object.entries(moveAsOne(from.places, from.main, further))) {
		const before = from.changes[name];
		changes[name] = {turn: before.turn.clone().multiply(turn), move: before.move.clone().add(move)};
	}
	useChanges(changes);
}

/** The turn of the active bone in degrees as {bend, twist, side}, about its own X, Y and Z. */
export function turnNumbers() {
	const {x, y, z} = new Euler().setFromQuaternion(boneChange(activeBone()).turn, TURN_ORDER);
	const degrees = (radians) => (radians * 180) / Math.PI;
	return {bend: degrees(x), twist: degrees(y), side: degrees(z)};
}

/** Set the turn of the active bone in degrees. The other selected bones go along as one with it. */
export function setTurnNumbers({bend, twist, side}) {
	if (turnReason()) {
		return;
	}
	const radians = (degrees) => (degrees * Math.PI) / 180;
	const wanted = new Quaternion().setFromEuler(new Euler(radians(bend), radians(twist), radians(side), TURN_ORDER));
	enterSpan();
	const from = snapshot();
	changePosed(from, {turn: from.changes[activeBone()].turn.clone().invert().multiply(wanted)});
}

/** Set the move of the active bone in the model's units. The other selected bones go along as one with it. */
export function setMove(move) {
	enterSpan();
	const from = snapshot();
	changePosed(from, {move: move.clone().sub(from.changes[activeBone()].move)});
}

/** Which of these parts have been changed. */
export function posedParts(names) {
	return names.filter((name) => activePose()?.changes[name]);
}

/** Put parts back as the clip has them. */
export function resetPosed(names) {
	const kept = Object.keys(activePose()?.changes ?? {}).filter((name) => !names.includes(name));
	useChanges(Object.fromEntries(kept.map((name) => [name, boneChange(name)])));
}

/** Drop the whole pose. */
export function discardPose() {
	setState({pose: null});
}

/** Send the pose to the server and wait until its job has ended and the page has taken in what came of it. */
export async function applyPose() {
	const {changes, span} = activePose();
	const list = Object.entries(changes).map(([bone, change]) => ({bone, ...change}));
	const fields = {version: state.version, clip: state.clipName, kind: "pose", changes: list, span};
	const {job} = await sendEdit(state.model.id, fields);
	await waitForJob(job);
}

/** Say what was done to one bone, such as "forearm.L twisted 12°". */
function describeChange(name) {
	const {turn, move} = boneChange(name);
	const words = [];
	const angle = 2 * Math.acos(Math.min(1, Math.abs(turn.w)));
	if (angle > LEAST_TURN) {
		const axis = new Vector3(turn.x, turn.y, turn.z).normalize();
		const shares = [["bent", axis.x], ["twisted", axis.y], ["turned sideways", axis.z]];
		const word = shares.find(([, share]) => Math.abs(share) > NAMED_SHARE)?.[0] ?? "turned";
		words.push(`${word} ${Math.round((angle * 180) / Math.PI)}°`);
	}
	if (move.length() > LEAST_MOVE) {
		words.push(`moved ${(move.length() * (state.rig?.scale ?? 1) * 100).toFixed(1)} cm`);
	}
	return `${name} ${words.join(" and ")}`;
}

/** Say the frames of a span. */
function describeSpan(span) {
	if (span.mode === "clip") {
		return "whole clip";
	}
	return span.mode === "frame" ? `frame ${span.frame}` : `frames ${span.start} to ${span.end}`;
}

/** Say in one line what the pose changes. */
export function describePose() {
	const {changes, span} = activePose();
	return `${describeParts(Object.keys(changes).map(describeChange))}, ${describeSpan(span)}`;
}
