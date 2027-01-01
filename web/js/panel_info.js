// The Info tab: plain facts of the selected clip, the props, and the files of the model.

import {el, formatFrames, formatGeneralChecks, formatSeconds, tip} from "./dom.js";
import {buildProps} from "./panel_props.js";
import {describeParts} from "./parts.js";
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

/**
 * Files of the open model as [description, value] pairs, and, when the events file has names that match no clip, their
 * number with the names as a third entry.
 */
function modelFacts({source}) {
	const facts = [
		["form_glb", source.glb],
		["form_blend", source.blend ?? "None"],
		["form_events", source.events ?? "None"],
		["form_checker", source.checker_config ?? formatGeneralChecks(state.limbs)],
	];
	const unmatched = state.eventsUnmatched ?? [];
	if (unmatched.length > 0) {
		// A description that outgrows the window does not open, so a long list is cut short.
		facts.push(["fact_unmatched", unmatched.length, describeParts(unmatched, 20)]);
	}
	return facts;
}

/**
 * Build a list out of [description, value, lead] entries, labeled with the descriptions' names. A `lead` is about this
 * very fact: its description shows it, and opens over the value as well.
 */
function buildFacts(facts) {
	const cells = facts.flatMap(([name, value, lead]) => [
		el("dt", {textContent: TIPS[name].name, dataset: tip(name, lead)}),
		el("dd", {textContent: value, dataset: lead ? tip(name, lead) : {}}),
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
	watch(["model", "limbs", "eventsUnmatched"], () => {
		modelSection.replaceChildren(el("h2", {textContent: "Model"}), buildFacts(modelFacts(state.model)), settings);
	});
}
