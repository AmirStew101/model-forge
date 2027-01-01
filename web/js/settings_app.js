// The Programs and AI tabs of Settings: what the server runs and where it is.

import {buildAiChoice} from "./ai_choice.js";
import {chosenProvider, settingOf} from "./ai_providers.js";
import {putSettings} from "./api.js";
import {buildDropdown, buildSetting, buildSwitch, buildText} from "./controls.js";
import {el} from "./dom.js";
import {buildFileRow} from "./file_row.js";
import {afterPress} from "./redraw.js";
import {UNSET, isUsual, pathChoice} from "./settings_paths.js";
import {loadSetup} from "./setup.js";
import {guarded, state} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/** The rows of Programs, by the server's names. */
const PROGRAMS = ["blender", "checker_dir", "modeling_scripts_dir", "game_dir"];

/** The server's name of the switch that keeps the user's name out of what the AI gets. */
const HIDE_NAME = "hide_user_name";

/** Send one setting and take in what the server made of it. An empty one goes back to the usual value. */
async function save(settings, name, value) {
	Object.assign(settings, await putSettings({[name]: value}));
	return settings[name];
}

/**
 * Build the row of a setting that is a path. While it is not set, a line says what that means. `tipName` names its
 * description, `choice` is as in settings_paths.js, `then` is called once a new path is kept, and `checked` when the setup
 * has been read again after it.
 */
function buildPathSetting(settings, name, {
	tipName = `set_${name}`, choice = pathChoice(name), then = () => {}, checked = () => {},
} = {}) {
	const line = el("p", {className: "hint"});
	const isFound = () => (settings[name] ? settings.found?.[name] : settings.found?.[name] || undefined);
	const row = buildFileRow({...choice, empty: "path_default", isFound, isUsual: () => isUsual(settings, name)});

	/** Bring the line up to date. An empty one can still be found by the server. */
	function describe() {
		const isUnset = !settings[name] && !settings.found?.[name];
		line.textContent = isUnset ? UNSET[name] ?? "" : "";
		row.setPlaceholder(isUnset ? choice.placeholder : "Found by itself");
	}

	describe();
	return buildSetting(tipName, row, settings[name], async (path) => {
		const kept = await save(settings, name, path);
		describe();
		then();
		// Other controls are on or off by what is there.
		guarded(loadSetup).then(checked);
		return kept;
	}, line);
}

/** Build the Programs tab. */
export function buildPrograms(root, settings) {
	const inUse = el("p", {className: "hint tools-in-use"});
	/** Say which copies of the two tools are in use, as the setup found them. */
	const checked = () => {
		inUse.textContent = state.setup?.checks.find((check) => check.id === "tools")?.detail ?? "";
	};
	checked();
	root.append(...PROGRAMS.map((name) => buildPathSetting(settings, name, {checked})));
	// One line for both, after the second of them.
	root.children[PROGRAMS.indexOf("modeling_scripts_dir")].after(inUse);
}

/** Build the switch that keeps the user's name from the AI, for a server that has it. */
function buildNameSwitch(settings) {
	if (!(HIDE_NAME in settings)) {
		return null;
	}
	const line = el("p", {className: "hint"});

	/** Say what the switch means as it stands. */
	function describe(isHidden) {
		line.textContent = isHidden
			? "Nothing with your Windows user name in it is given to the AI, so the work folder has to be outside your user folder."
			: "The AI may see your Windows user name, in the paths and names of files it is given.";
	}

	describe(settings[HIDE_NAME]);
	const control = buildSwitch(TIPS.set_hide_user_name.name);
	return buildSetting("set_hide_user_name", control, settings[HIDE_NAME], async (value) => {
		const kept = await save(settings, HIDE_NAME, value);
		describe(kept);
		return kept;
	}, line);
}

/**
 * Build the row of a setting with a list of answers, {value, label, about?}, with the chosen one's description under it.
 * `other` names the entry for an answer that is not listed, or is null. `then` is called once a new answer is kept.
 */
function buildChoiceSetting(settings, name, tipName, {other = null, hint = "", then = () => {}}) {
	const current = settings[name];
	const options = [...settings.choices[name]];
	const line = el("p", {className: "hint"});
	if (current === "") {
		options.unshift({value: "", label: "Its usual one"});
	}

	/** Write what is known about an answer. */
	function describe(value) {
		const about = options.find((option) => option.value === value)?.about;
		line.textContent = [about && `${about.replace(/\.$/, "")}.`, hint].filter(Boolean).join(" ");
	}

	describe(current);
	return buildSetting(tipName, buildDropdown(options, other), current, async (value) => {
		const kept = await save(settings, name, value);
		describe(kept);
		then();
		return kept;
	}, line);
}

/** Build the row of a setting that is typed, with a line under it. `then` is called once a new answer is kept. */
function buildTextSetting(settings, name, tipName, {look, hint = "", then = () => {}}) {
	const line = el("p", {className: "hint", textContent: hint});
	return buildSetting(tipName, buildText(look), settings[name], async (value) => {
		const kept = await save(settings, name, value);
		then();
		guarded(loadSetup);
		return kept;
	}, line);
}

/**
 * Build the rows of the chosen program: only those it has. `redraw` draws them again, and `retell` says again above them
 * what is known about the program.
 */
function buildProviderRows(settings, redraw, retell) {
	const chosen = chosenProvider(settings);
	if (!chosen) {
		return [];
	}
	const [program, command, model, effort] = ["program", "command", "model", "effort"].map((field) => (
		settingOf(chosen.id, field)
	));
	const hasList = (name) => (settings.choices?.[name] ?? []).length > 0;
	const rows = [];
	if (program in settings) {
		const title = `Choose the program of ${chosen.name}`;
		const choice = {want: "file", ext: [".exe", ".cmd", ".bat"], title, placeholder: "Not set"};
		/** Another program can have other models. */
		const then = () => {
			retell();
			redraw();
		};
		rows.push(buildPathSetting(settings, program, {tipName: "set_ai_program", choice, then}));
	}
	if (command in settings) {
		const look = {isCommand: true, placeholder: "my-agent --task {brief}"};
		const hint = "The app fills in {brief}, {folder} and {model}.";
		rows.push(buildTextSetting(settings, command, "set_ai_command", {look, hint, then: retell}));
	}
	if (model in settings) {
		// Another model can take other efforts.
		rows.push(hasList(model)
			? buildChoiceSetting(settings, model, "set_ai_model", {other: "Other…", then: redraw})
			: buildTextSetting(settings, model, "set_ai_model", {look: {placeholder: "Not set"}}));
	}
	if (effort in settings && hasList(effort)) {
		rows.push(buildChoiceSetting(settings, effort, "set_ai_effort", {hint: "A higher effort takes longer."}));
	}
	return rows;
}

/** Build the AI tab. */
export function buildAi(root, settings) {
	if (!settings.providers) {
		root.append(el("p", {className: "problem", textContent: OFF.older_app}));
		return;
	}
	const rows = el("div");

	/** Draw the rows of the chosen program. */
	function drawRows() {
		rows.replaceChildren(...buildProviderRows(settings, () => afterPress(drawRows), choice.refresh));
	}

	const choice = buildAiChoice(settings, () => {
		afterPress(drawRows);
		guarded(loadSetup);
	});
	drawRows();
	root.append(
		choice.row,
		rows,
		el("h4", {textContent: "Whichever you choose"}),
		buildPathSetting(settings, "ai_workspace_root"),
		...[buildNameSwitch(settings)].filter(Boolean),
	);
}
