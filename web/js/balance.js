// The balance of a clip: reading what was measured, measuring it, and what it says at a frame.

import * as api from "./api.js";
import {followJob} from "./jobs.js";
import {setState, state, versionEntry, watch} from "./state.js";

/** Measurements being read now, so none is asked for twice. */
const asked = new Set();

/** Name under which a version's measurement of a clip is kept. The hash is in it because numbers are used again. */
function keyOf(number, clip) {
	return `${state.model.id}/${versionEntry(number).sha256}/${clip}`;
}

/** What was measured of the selected clip in a version, {ran: false} when it was not, or null while it is unknown. */
export function balanceOf(number) {
	if (!state.model || number === null || !state.clipName || !versionEntry(number)) {
		return null;
	}
	return state.physics[keyOf(number, state.clipName)] ?? null;
}

/** Read the measurements the page shows now and does not have yet. */
async function readShown() {
	if (!state.model || !state.clipName || !(state.balance || state.tab === "balance")) {
		return;
	}
	const versions = [[state.version, state.clips]];
	if (state.compare) {
		versions.push([state.otherVersion, state.otherClips]);
	}
	for (const [number, clips] of versions) {
		const key = keyOf(number, state.clipName);
		const known = state.physics[key] || asked.has(key) || !clips.some((clip) => clip.name === state.clipName);
		if (!known) {
			asked.add(key);
			// The tab shows why it could not be read, in the place of what was measured.
			const result = await api.getBalance(state.model.id, number, state.clipName)
				.catch((error) => ({ran: false, problem: error.message}));
			asked.delete(key);
			setState({physics: {...state.physics, [key]: result}});
		}
	}
}

/** Measure clips of the version in view, or every clip of the whole body and the legs. */
export async function measureBalance(clips) {
	const {job} = await api.runBalance(state.model.id, state.version, clips);
	await followJob(job);
}

/** Take in a measuring job that has ended: what is known may be out of date, and some clips may have failed. */
export async function takeBalance(job) {
	setState({physics: {}});
	const {result} = await api.getJob(job.id);
	const failed = Object.entries(result?.failed ?? {});
	if (failed.length > 0) {
		const [[clip, reason]] = failed;
		const more = failed.length > 1 ? ` (and ${failed.length - 1} more)` : "";
		throw new Error(`${clip} could not be measured${more}: ${reason}`);
	}
}

/** Keep reading what the page comes to show. */
export function followBalance() {
	watch(["balance", "tab", "clipName", "version", "model", "compare", "otherVersion", "physics"], () => {
		readShown();
	});
}

/** Place of a frame among a measurement's samples, as the sample before it and the share of the way to the next. */
export function sampleAt({frames}, frame) {
	const after = frames.findIndex((sample) => sample >= frame);
	if (after === -1) {
		return {index: frames.length - 1, share: 0};
	}
	if (after === 0) {
		return {index: 0, share: 0};
	}
	return {index: after - 1, share: (frame - frames[after - 1]) / (frames[after] - frames[after - 1])};
}

/** The number of the sample nearest to a frame. */
export function nearestSample(result, frame) {
	const {index, share} = sampleAt(result, frame);
	return share > 0.5 ? index + 1 : index;
}

/** How far past the edge counts as off balance, in meters, when a result does not say. */
const OFF_BALANCE_LIMIT = 0.1;

/**
 * How well the body is held at a sample: "held", "leaning" when only one of the two margins is negative, "falling" when
 * both are, or null where nothing was measured. The plain margin takes the body as standing still, the dynamic one counts
 * the push of its motion, so a step of a walk is no fall.
 */
export function levelAt(result, sample) {
	const plain = result.margin[sample];
	if (plain === null) {
		return null;
	}
	// Null where the body hardly presses on the floor, which says nothing against it.
	const dynamic = result.dynamic_margin ? result.dynamic_margin[sample] : plain;
	// The same limit the findings use, so a walk's ordinary steps are not drawn as a fault.
	const limit = result.limits?.off_balance ?? OFF_BALANCE_LIMIT;
	if (plain < -limit && dynamic !== null && dynamic < -limit) {
		return "falling";
	}
	return plain < 0 || (dynamic !== null && dynamic < 0) ? "leaning" : "held";
}

/** Whether a frame is where the body lies or rolls on the ground. */
function isOnGround(result, frame) {
	return result.on_ground.some(([start, end]) => frame >= start && frame <= end);
}

/** Say how the body is held at a frame, in one line. */
export function describeBalance(result, frame) {
	if (isOnGround(result, frame)) {
		return "On the ground: not measured";
	}
	if (result.flight.some(({start, end}) => frame > start && frame < end)) {
		return "In the air";
	}
	const sample = nearestSample(result, frame);
	const level = levelAt(result, sample);
	if (level === null) {
		return "Nothing holds it up here";
	}
	const plain = result.margin[sample];
	const inCentimeters = (margin) => Math.round(Math.abs(margin) * 100);
	if (level === "held") {
		return `In balance, ${inCentimeters(plain)} cm from the edge`;
	}
	if (level === "falling") {
		// The nearer of the two marks, which is also what the findings judge by.
		const nearer = Math.max(plain, result.dynamic_margin?.[sample] ?? plain);
		return `Off balance, ${inCentimeters(nearer)} cm past the edge`;
	}
	return plain < 0 ? "Leaning out, but its motion holds it" : "Over its feet, but its motion would tip it";
}

/**
 * The spans of frames that are not held, as [{first, last, level}]. A sample stands for the time halfway to the ones
 * beside it.
 */
export function troubledSpans(result) {
	const {frames} = result;
	const spans = [];
	frames.forEach((frame, sample) => {
		const level = levelAt(result, sample);
		if (level !== "leaning" && level !== "falling") {
			return;
		}
		const first = sample === 0 ? frame : (frames[sample - 1] + frame) / 2;
		const last = sample === frames.length - 1 ? frame : (frame + frames[sample + 1]) / 2;
		const before = spans.at(-1);
		if (before?.level === level && before.last === first) {
			before.last = last;
		}
		else {
			spans.push({first, last, level});
		}
	});
	return spans;
}
