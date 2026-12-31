// Posing by hand: turning and moving the selected bones, seeing it at once, and applying it.

import {Euler, Quaternion, Vector3} from "three";
import {sendEdit} from "./api.js";
import {followJob} from "./jobs.js";
import {poseReason} from "./off.js";
import {describeParts} from "./parts.js";
import {seekClipFrame} from "./player.js";
import {poseWeight} from "./pose_rule.js";
import {activePose, clipKey, currentFrame, setState, state, toSourceFrame} from "./state.js";

/** Order in which the three turns shown as numbers are put together. */
const TURN_ORDER = "YXZ";

/** Smallest turn and move that count, in radians and in the model's units. */
const LEAST_TURN = 1e-5;
const LEAST_MOVE = 1e-6;

/** How much of a turn has to be about one axis for the summary to name it after that axis. */
const NAMED_SHARE = 0.999;

/** Whether the selected bones can be posed now. */
export function isPosing() {
	return state.posing && poseReason() === null;
}

/** The bone that carries the handle and the numbers: the one selected last. */
export function activeBone() {
	return state.parts.at(-1) ?? null;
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
	const mode = spanMode();
	setState({blends: {...state.blends, [mode]: blend}});
	const pose = activePose();
	if (pose) {
		setState({pose: {...pose, span: {...pose.span, blend}}});
	}
}

/** Go to where the pose shows in full, so that a change is seen as it is made. */
export function enterSpan() {
	const pose = activePose();
	if (!pose || poseWeight(pose.span, toSourceFrame(state.time * state.fps)) === 1) {
		return;
	}
	const {frame, start, end} = pose.span;
	const now = toSourceFrame(currentFrame());
	seekClipFrame(frame ?? Math.min(end, Math.max(start, now)));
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

/** What every bone has been changed by now, for changePosed to start from. */
export function snapshot() {
	const names = [...new Set([...Object.keys(activePose()?.changes ?? {}), ...state.parts])];
	return Object.fromEntries(names.map((name) => [name, boneChange(name)]));
}

/**
 * Turn and move all selected bones further than they were in a snapshot: `turn` in each bone's own axes, `move` in its
 * parent's.
 */
export function changePosed(from, {turn = new Quaternion(), move = new Vector3()}) {
	const changes = {...from};
	for (const name of state.parts) {
		changes[name] = {turn: from[name].turn.clone().multiply(turn), move: from[name].move.clone().add(move)};
	}
	useChanges(changes);
}

/** The turn of the active bone in degrees as {bend, twist, side}, about its own X, Y and Z. */
export function turnNumbers() {
	const {x, y, z} = new Euler().setFromQuaternion(boneChange(activeBone()).turn, TURN_ORDER);
	const degrees = (radians) => (radians * 180) / Math.PI;
	return {bend: degrees(x), twist: degrees(y), side: degrees(z)};
}

/** Set the turn of the active bone in degrees. The other selected bones turn by as much as it does. */
export function setTurnNumbers({bend, twist, side}) {
	const radians = (degrees) => (degrees * Math.PI) / 180;
	const wanted = new Quaternion().setFromEuler(new Euler(radians(bend), radians(twist), radians(side), TURN_ORDER));
	enterSpan();
	const from = snapshot();
	changePosed(from, {turn: from[activeBone()].turn.clone().invert().multiply(wanted)});
}

/** Set the move of the active bone in the model's units. The other selected bones move by as much as it does. */
export function setMove(move) {
	enterSpan();
	const from = snapshot();
	changePosed(from, {move: move.clone().sub(from[activeBone()].move)});
}

/** Undo what was done to the selected bones. */
export function resetPosed() {
	const changes = snapshot();
	state.parts.forEach((name) => delete changes[name]);
	useChanges(changes);
}

/** Drop the whole pose. */
export function discardPose() {
	setState({pose: null});
}

/** Send the pose to the server and follow its job. */
export async function applyPose() {
	const {changes, span} = activePose();
	const list = Object.entries(changes).map(([bone, change]) => ({bone, ...change}));
	const fields = {version: state.version, clip: state.clipName, kind: "pose", changes: list, span};
	const {job} = await sendEdit(state.model.id, fields);
	await followJob(job);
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
