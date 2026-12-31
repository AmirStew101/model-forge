// Keeps the place in the URL hash, #model=<id>&v=<n>&clip=<name>&t=<frame>, so a reload returns to it.
// While comparing, &compare=<n> names the version beside it, &follow=1 is there while the cameras follow
// the model, and &parts=<names> and &range=<first>-<last> or &range=clip hold the selection.

import {currentFrame, state, toSourceFrame, watch} from "./state.js";

/** Pause before the address is written, so dragging along the timeline does not write it for every frame. */
const WRITE_DELAY_MILLISECONDS = 250;

let timer = null;

/** Read a whole number from the hash, or undefined when it is missing or not a number. */
function readNumber(fields, name) {
	const number = Number.parseInt(fields.get(name), 10);
	return Number.isNaN(number) ? undefined : number;
}

/**
 * Read the place in the address as {model, version, clip, frame, other, follow, parts, range, wholeClip}. Missing ones
 * are undefined, or empty for the parts.
 */
export function readAddress() {
	const fields = new URLSearchParams(location.hash.slice(1));
	const range = /^(\d+)-(\d+)$/.exec(fields.get("range") ?? "");
	return {
		model: fields.get("model") ?? undefined,
		version: readNumber(fields, "v"),
		clip: fields.get("clip") ?? undefined,
		frame: readNumber(fields, "t"),
		other: readNumber(fields, "compare"),
		follow: fields.get("follow") === "1",
		parts: (fields.get("parts") ?? "").split(",").filter(Boolean),
		range: range ? [Number(range[1]), Number(range[2])] : undefined,
		wholeClip: fields.get("range") === "clip",
	};
}

/** Write the place in view into the address without adding to the browser's history. */
function writeAddress() {
	clearTimeout(timer);
	timer = null;
	if (!state.model) {
		return;
	}

	const fields = new URLSearchParams({model: state.model.id, v: state.version});
	if (state.clipName) {
		fields.set("clip", state.clipName);
		// A new timing is gone after a reload, so the frame is written in the version's own timing.
		fields.set("t", Math.round(toSourceFrame(currentFrame())));
	}
	if (state.compare) {
		fields.set("compare", state.otherVersion);
	}
	if (state.follow) {
		fields.set("follow", 1);
	}
	if (state.parts.length > 0) {
		fields.set("parts", state.parts.join(","));
	}
	if (state.range) {
		fields.set("range", state.range.map((frame) => Math.round(toSourceFrame(frame))).join("-"));
	}
	else if (state.wholeClip) {
		fields.set("range", "clip");
	}
	history.replaceState(null, "", `#${fields}`);
}

/** Write the address soon after the place changes. While playing it waits for the pause, or for the page to close. */
export function keepAddress() {
	const kept = [
		"model", "version", "clipName", "time", "playing", "compare", "otherVersion", "follow", "parts", "range", "wholeClip",
	];
	watch(kept, () => {
		if (!state.playing && timer === null) {
			timer = setTimeout(writeAddress, WRITE_DELAY_MILLISECONDS);
		}
	});
	addEventListener("pagehide", writeAddress);
}
