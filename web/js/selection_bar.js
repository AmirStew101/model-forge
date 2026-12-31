// The bar over the timeline that says what is selected: which parts, on which frames.

import {el, formatFrames, setOff, setPressed, setTipLead, tip} from "./dom.js";
import {clearSelection, describeParts, selectedFrames} from "./parts.js";
import {setState, state, watch} from "./state.js";
import {OFF} from "./tips_text.js";

/** Say the selected frames in words. */
function framesText() {
	const [first, last] = selectedFrames();
	if (first === null) {
		return "whole clip";
	}
	return state.range ? `frames ${formatFrames(first, last)}` : `frame ${first}`;
}

/** Build the bar and keep it up to date. Returns the element. */
export function buildSelectionBar() {
	const words = el("span", {className: "selection-words", dataset: tip("selection")});
	const frame = el("button", {textContent: "This frame", dataset: tip("span_frame")});
	const section = el("button", {textContent: "Section", dataset: tip("span_section")});
	const clip = el("button", {textContent: "Whole clip", dataset: tip("span_clip")});
	const clear = el("button", {className: "quiet", textContent: "Clear", dataset: tip("clear_selection")});
	frame.onclick = () => setState({range: null, wholeClip: false});
	clip.onclick = () => setState({range: null, wholeClip: true});
	clear.onclick = clearSelection;

	/** Show the selection as it is now. */
	function draw() {
		const parts = state.parts.length > 0 ? describeParts(state.parts) : "no part";
		words.textContent = `${parts} · ${framesText()}`;
		setTipLead(words, state.parts.join(", "));
		setPressed(frame, state.range === null && !state.wholeClip);
		setPressed(section, state.range !== null);
		setPressed(clip, state.wholeClip);
		setOff(section, state.range === null ? OFF.no_section : null);
		setOff(clear, state.parts.length === 0 && state.range === null && !state.wholeClip ? OFF.no_selection : null);
	}

	watch(["parts", "range", "wholeClip", "time", "retime", "clipName"], draw);
	draw();
	return el(
		"div",
		{className: "selection-bar"},
		words,
		clear,
		el("div", {className: "segments", role: "group", "aria-label": "Frames"}, frame, section, clip),
	);
}
