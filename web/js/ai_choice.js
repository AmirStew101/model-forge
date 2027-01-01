// The dropdown that chooses the AI, with what is known about the chosen program. It is in Settings and in the Setup panel.

import {PROVIDER, chosenProvider, providerOptions} from "./ai_providers.js";
import {buildAiSteps} from "./ai_steps.js";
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
	// A step that is not done says what stops the program, right above this, with the control that puts it right.
	const isSaid = (chosen.steps ?? []).some(({state}) => state !== "done");
	const main = [
		buildLine("ai_kept", `${containment.title}.`, containment.text),
		buildLine("ai_sends", "What it sends.", sends),
	];
	if (isShort) {
		return main;
	}
	return [
		problem && !isSaid && el("p", {className: "ai-problem", textContent: problem}),
		...main,
		adds && buildLine("ai_adds", "What it adds.", adds),
		unproven && buildLine("ai_unproven", "Not tried out yet.", unproven),
	].filter(Boolean);
}

/**
 * Build the row, with what the chosen program needs and what is known about it. `settings` is brought up to date when
 * another one is chosen or a step is done, and then `then` is called. `isShort` is as in describeProvider. Returns
 * {row, refresh}; `refresh` shows everything again after `settings` has changed.
 */
export function buildAiChoice(settings, then, isShort = false) {
	const control = buildDropdown(providerOptions(settings));
	const about = el("div", {className: "hint ai-about"});
	const steps = buildAiSteps(settings, async () => {
		refresh();
		await then();
	});

	/** Show what is known now. A program that is found by now no longer says that it is not installed. */
	function refresh() {
		const labels = new Map(providerOptions(settings).map(({value, label}) => [value, label]));
		control.root.querySelectorAll("option").forEach((option) => {
			option.textContent = labels.get(option.value) ?? option.textContent;
		});
		steps.refresh();
		about.replaceChildren(...describeProvider(settings, isShort));
	}

	refresh();
	const note = el("div", {className: "ai-note"}, steps.root, about);
	const row = buildSetting("set_ai_provider", control, settings[PROVIDER], async (value) => {
		Object.assign(settings, await putSettings({[PROVIDER]: value}));
		refresh();
		await then();
		return settings[PROVIDER];
	}, note);
	return {row, refresh};
}
