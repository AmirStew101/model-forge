// What the window shows while the library is empty: one plain line in each part, and in the middle the ways to a model.

import {showAddModel} from "./dialogs.js";
import {el, setOff, tip} from "./dom.js";
import {openSample} from "./setup.js";
import {showSetup} from "./setup_panel.js";
import {guarded, state, watch} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/** What each side part will hold, by the id of its element. */
const LINES = {
	clips: {
		clips: "The animations of your model will be listed here.",
		parts: "The parts of your model will be listed here.",
	},
	timeline: "The timeline of the animation you pick will be here.",
	panels: {
		result: "What a change did will be shown here.",
		notes: "Notes you write about an animation will be kept here.",
		faults: "What the checks find will be listed here.",
		balance: "Whether the body is held up will be shown here.",
		changes: "How two versions differ will be listed here.",
		model: "Measurements of the model itself will be shown here.",
		info: "Facts about the animation and its files will be shown here.",
	},
};

/** Build a button named after its description. */
function buildButton(name, className, run) {
	return el("button", {className, textContent: TIPS[name].name, dataset: tip(name), onclick: run});
}

/** Put the lines into the parts of the page, and show them only while there is no model at all. */
export function buildNoModel() {
	const workspace = document.getElementById("workspace");
	const notes = Object.keys(LINES).map((id) => {
		const line = el("p", {className: "no-model-line"});
		document.getElementById(id).append(line);
		return {id, line};
	});
	const sample = buildButton("setup_sample", "primary", async () => {
		setOff(sample, OFF.busy);
		await guarded(openSample);
		draw();
	});
	const own = buildButton("add_model", "", () => showAddModel());
	const middle = el(
		"div",
		{className: "no-model-middle"},
		el("h2", {textContent: "No model yet"}),
		el("p", {textContent: "Open the sample to try the app, or add a character of your own."}),
		el(
			"div",
			{className: "first-buttons"},
			sample,
			own,
			buildButton("setup_open", "", () => showSetup()),
		),
	);
	document.getElementById("viewport").append(middle);

	/** Show or hide everything, with the line of the open tab. */
	function draw() {
		workspace.classList.toggle("no-model", state.models?.length === 0);
		const open = {clips: state.leftTab, panels: state.tab};
		notes.forEach(({id, line}) => {
			line.textContent = typeof LINES[id] === "string" ? LINES[id] : LINES[id][open[id]];
		});
		// While the checks are still being read the sample is taken to be there.
		const hasSample = state.setup?.sample?.available ?? true;
		setOff(sample, hasSample ? null : OFF.no_sample);
		sample.classList.toggle("primary", hasSample);
		own.classList.toggle("primary", !hasSample);
	}

	watch(["models", "tab", "leftTab", "setup"], draw);
	draw();
}
