// A fault in words and numbers: what was measured, its value, its limit, and how far the one is past the other.

import {sampleAt} from "./balance.js";
import {formatFrames} from "./dom.js";

/** What each measure is called, by the check and the measure as the app reads them from the checker's sentence. */
const MEASURES = {
	"limit turn": "Turn from rest",
	"limit elbow_bend": "Elbow bend",
	"limit elbow_sideways": "Elbow bend to the side",
	"limit elbow_own_side_mm": "Elbow, from the middle of the chest",
	"limit forearm_roll": "Forearm roll",
	"limit wrist_nod": "Wrist bend",
	"limit wrist_tilt": "Wrist tilt to the side",
	"limit wrist_ellipse": "Wrist bend and tilt together, as a share of what is allowed",
	"limit wrist_twist": "Wrist twist",
	"limit curl": "Finger curl",
	"limit spread": "Finger spread",
	"limit twist": "Finger twist",
	"limit thumb_curl": "Thumb curl",
	"limit thumb_spread": "Thumb spread",
	"limit thumb_twist": "Thumb twist",
	"limit spread_of_allowed": "Finger spread, as a share of what its curl allows",
	"limit tip_over_middle": "Curl of the tip against the middle joint",
	"limit neighbour_index": "Curl apart from the next finger",
	"limit neighbour_other": "Curl apart from the next finger",
	"limit slid": "Distance off its joint",
	"hinge bend": "Knee bend",
	"hinge off its foot": "Knee turned away from its foot",
	"floor skin": "Lowest point of the skin",
	"floor bone": "Height of the bone",
	"floor floats": "Lowest point of the body",
	"slide creep": "Way the standing foot creeps",
	"slide drag": "Way the foot is dragged",
	"pop turns": "Turn within one frame",
	"pop moves": "Way within one frame",
	"pop jumps": "Jump within one frame",
	"loop loop seam": "Last pose against the first",
	"join start": "First pose against the clip before",
	"join end": "Last pose against the clip after",
	"aim aim": "Off its target",
	"roll roll": "Roll about the barrel",
	"jaw opening": "Jaw opening",
	"jaw turns": "Jaw off its hinge",
	"jaw not shut": "Jaw opening while at rest",
	"tell tell": "Warning before the hit",
	"tell warns": "Warning before the hit",
	"tell striking": "Wind-up before the blow",
	"tell body window": "Way of the body during the hit",
	"kind single key": "Tracks with one key",
	"kind leaves": "Bones without keys",
	"kind keys": "Bones of another kind of clip",
	"events outside": "Event outside the clip",
	"events last frame": "Length in the events file",
	"events window": "Hit window",
	"events contact_damage": "Part that hits",
	"events shows": "What the hand holds",
	"events no entry": "Entry in the events file",
	"through through": "Depth into each other",
};

/** Measures that are heights over the floor. */
const HEIGHTS = ["skin", "bone", "floats"];

/** Say what a fault measures. A sentence of a checker the app does not know has only its check's name. */
export function measureName(fault) {
	return MEASURES[`${fault.check} ${fault.what}`] ?? fault.check;
}

/** Write a number with fewer figures after the point the larger it is, and with a true minus. */
function write(number) {
	const size = Math.abs(number);
	const places = size >= 10 ? 1 : size >= 1 ? 2 : 3;
	return String(Number(number.toFixed(places))).replace("-", "−");
}

/** Write a number with a fault's unit. */
export function withUnit(fault, number) {
	const unit = fault.unit ?? "";
	return `${write(number)}${unit === "°" || unit === "" ? unit : `\u00a0${unit}`}`;
}

/** Say a measured value. A height is said as one over or under the floor. */
export function valueText(fault, value) {
	if (fault.check === "floor" && HEIGHTS.includes(fault.what)) {
		return `${withUnit(fault, Math.abs(value))} ${value < 0 ? "under" : "over"} the floor`;
	}
	return withUnit(fault, value);
}

/** Say what is allowed, or null when the checker gave no limit. */
export function limitText(fault) {
	if (!fault.range) {
		return null;
	}
	const [low, high] = fault.range;
	if (low !== null && high !== null) {
		return low === high ? `exactly ${withUnit(fault, low)}` : `${withUnit(fault, low)} to ${withUnit(fault, high)}`;
	}
	if (high !== null) {
		return `at most ${valueText(fault, high)}`;
	}
	return fault.check === "floor" ? `at most ${valueText(fault, low)}` : `at least ${withUnit(fault, low)}`;
}

/** How far a value is past a fault's limit: above 0 when it is over the highest, below 0 when under the lowest, or 0. */
export function pastLimit(fault, value) {
	const [low, high] = fault.range ?? [null, null];
	if (high !== null && value > high) {
		return value - high;
	}
	return low !== null && value < low ? value - low : 0;
}

/** Say how far a value is past the limit and which way, or null when it is not. */
export function pastText(fault, value) {
	const past = pastLimit(fault, value);
	if (past === 0) {
		return null;
	}
	const amount = withUnit(fault, Math.abs(past));
	if (fault.check === "floor") {
		return `${amount} too ${past > 0 ? "high" : "low"}`;
	}
	return `${amount} ${past > 0 ? "over" : "under"}`;
}

/** What a fault measured at a frame: between the checker's samples, or its worst value when it gave no others. */
export function valueAt(fault, frame) {
	if (!fault.series) {
		return fault.value ?? null;
	}
	const {frames, values} = fault.series;
	const {index, share} = sampleAt({frames}, frame);
	return share > 0 ? values[index] + (values[index + 1] - values[index]) * share : values[index];
}

/** Say the frames a fault is on, and where it is worst. */
export function framesText(fault) {
	if (fault.frames === null) {
		return fault.frame === null || fault.frame === undefined ? "whole clip" : formatFrames(fault.frame);
	}
	const frames = formatFrames(...fault.frames);
	const isOne = fault.frames[0] === fault.frames[1];
	return isOne || fault.frame === null || fault.frame === undefined ? frames : `${frames}, worst on ${formatFrames(fault.frame)}`;
}
