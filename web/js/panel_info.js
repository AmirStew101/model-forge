// The Info tab: plain facts of the selected clip, the props, and the files of the model.

import {el, formatFrames, formatSeconds, tip} from "./dom.js";
import {buildProps} from "./panel_props.js";
import {showSettings} from "./settings_dialog.js";
import {shownClip, state, watch} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Name of each clip kind. */
const KINDS = {full_body: "Full body", upper_body: "Upper body", legs: "Legs", face: "Face"};

/** Facts of a clip as [description, value] pairs. Those the API does not give are left out. */
function clipFacts(clip) {
	const facts = [
		["fact_kind", KINDS[clip.kind] ?? "Other"],
		["fact_frames", clip.frames],
		["fact_length", formatSeconds(clip.duration)],
		["fact_loop", clip.loop ? "Yes" : "No"],
		["fact_tracks", clip.tracks],
	];
	if (clip.hit_windows.length > 0) {
		facts.push(["fact_hits", clip.hit_windows.map((span) => formatFrames(...span)).join(", ")]);
	}
	if (clip.bones_keyed) {
		facts.push(["fact_bones", clip.bones_keyed.join(", ")]);
	}
	return facts;
}

/** Files of the open model as [description, value] pairs. */
function modelFacts({source}) {
	return [
		["form_glb", source.glb],
		["form_blend", source.blend ?? "None"],
		["form_events", source.events ?? "None"],
		["form_checker", source.checker_config ?? "None"],
	];
}

/** Build a list out of [description, value] pairs, labeled with the descriptions' names. */
function buildFacts(facts) {
	const cells = facts.flatMap(([name, value]) => [
		el("dt", {textContent: TIPS[name].name, dataset: tip(name)}),
		el("dd", {textContent: value}),
	]);
	return el("dl", {}, ...cells);
}

/** Build the Info tab. */
export function buildInfo(root) {
	const clipSection = el("section");
	const modelSection = el("section");
	const settings = el("button", {textContent: "Model settings…", dataset: tip("model_settings")});
	settings.onclick = () => showSettings("model");
	root.append(clipSection, buildProps(), modelSection);
	watch(["clips", "otherClips", "clipName"], () => {
		const clip = shownClip();
		clipSection.replaceChildren(buildFacts(clip ? clipFacts(clip) : []));
	});
	watch(["model"], () => {
		modelSection.replaceChildren(el("h2", {textContent: "Model"}), buildFacts(modelFacts(state.model)), settings);
	});
}
