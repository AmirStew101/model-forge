// The rule a pose made by hand follows, as backend/pose_change.py has it.
//
// q'(t) = q(t) * slerp(identity, d, w(t)) and p'(t) = p(t) + w(t) * m, with w from `poseWeight`.

import {Quaternion, Vector3} from "three";

/** With no blend the change starts and ends within this many frames of the span. */
const SUDDEN = 0.01;

/**
 * How much of a change there is at a frame, from 0 to 1. `span` is {mode: "frame", frame, blend},
 * {mode: "range", start, end, blend} or {mode: "clip"}.
 */
export function poseWeight(span, frame) {
	if (span.mode === "clip") {
		return 1;
	}
	const [start, end] = span.mode === "frame" ? [span.frame, span.frame] : [span.start, span.end];
	const outside = Math.max(start - frame, frame - end, 0);
	const share = Math.min(1, Math.max(0, 1 - outside / (span.blend || SUDDEN)));
	return share * share * (3 - 2 * share);
}

/** The frame nearest to `now` at which a change shows in full. */
export function fullFrame({mode, frame, start, end}, now) {
	if (mode === "clip") {
		return now;
	}
	return mode === "frame" ? frame : Math.min(end, Math.max(start, now));
}

/** Add a change to a bone that stands in the clip's own pose. A change is {rotation?: [x,y,z,w], translation?: [x,y,z]}. */
export function changeBone(bone, {rotation, translation}, weight) {
	if (rotation) {
		const turn = new Quaternion(...rotation);
		// The same turn has two quaternions; this one goes the short way.
		if (turn.w < 0) {
			turn.set(-turn.x, -turn.y, -turn.z, -turn.w);
		}
		bone.quaternion.multiply(new Quaternion().slerp(turn, weight));
	}
	if (translation) {
		bone.position.addScaledVector(new Vector3(...translation), weight);
	}
}
