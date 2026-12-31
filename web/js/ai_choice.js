// The dropdown that chooses the AI, with what is known about the chosen program. It is in Settings and in the Setup panel.

import {PROVIDER, chosenProvider, providerOptions} from "./ai_providers.js";
import {putSettings} from "./api.js";
import {buildDropdown, buildSetting} from "./controls.js";
import {el, tip} from "./dom.js";

/** Build a line that starts with what it is about. */
function buildLine(name, title, text) {
	return el("p", {dataset: tip(name)}, el("b", {textContent: `${title} `}), text);
}

/**
 * Say what is known about the chosen program, in the server's own words. What stops it from working comes first.
 * `isShort` leaves only how well it is kept in its folder and what it sends.
 */
function describeProvider(settings, isShort) {
	const chosen = chosenProvider(settings);
	if (!chosen) {
		return ["Notes cannot be sent to an AI. Everything else works."];
	}
	const {problem, containment, sends, adds, not_proven: unproven} = chosen;
	const main = [
		buildLine("ai_kept", `${containment.title}.`, containment.text),
		buildLine("ai_sends", "What it sends.", sends),
	];
	if (isShort) {
		return main;
	}
	return [
		problem && el("p", {className: "ai-problem", textContent: problem}),
		...main,
		adds && buildLine("ai_adds", "What it adds.", adds),
		unproven && buildLine("ai_unproven", "Not tried out yet.", unproven),
	].filter(Boolean);
}

/**
 * Build the row. `settings` is brought up to date when another one is chosen, and then `then` is called. `isShort` is as
 * in describeProvider. Returns {row, refresh}; `refresh` says again what is known, after `settings` has changed.
 */
export function buildAiChoice(settings, then, isShort = false) {
	const about = el("div", {className: "hint ai-about"});

	/** Say what is known now. */
	function refresh() {
		about.replaceChildren(...describeProvider(settings, isShort));
	}

	refresh();
	const control = buildDropdown(providerOptions(settings));
	const row = buildSetting("set_ai_provider", control, settings[PROVIDER], async (value) => {
		Object.assign(settings, await putSettings({[PROVIDER]: value}));
		refresh();
		await then();
		return settings[PROVIDER];
	}, about);
	return {row, refresh};
}
