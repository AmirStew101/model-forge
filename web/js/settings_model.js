// The Model tab of Settings: the open model's name, files, player distance, limits and test poses.

import {changeModel} from "./actions.js";
import {buildNumber, buildSetting, buildText} from "./controls.js";
import {el, formatGeneralChecks} from "./dom.js";
import {buildFileRow, folderOf} from "./file_row.js";
import {buildLimits} from "./limits.js";
import {saveModelChoices} from "./settings.js";
import {buildTestPoses} from "./settings_poses.js";
import {DISTANCE} from "./settings_view.js";
import {setState, state} from "./state.js";
import {OFF} from "./tips_text.js";

/** The model's files: the API's name, the description, the ending and the title of Browse. */
const FILES = [
	["glb", "form_glb", [".glb"], "Choose the model’s file"],
	["blend", "form_blend", [".blend"], "Choose the Blender file"],
	["events", "form_events", [".json"], "Choose the events file"],
	["checker_config", "form_checker", [".json"], "Choose the checker config"],
	["physics_config", "form_physics", [".json"], "Choose the balance config"],
];

/** Build the row of one of the model's files. The one it came from can only be looked at. */
function buildFile([name, tipName, ext, title]) {
	const isFound = () => state.model.source.found?.[name];
	const near = () => folderOf(state.model.source.glb);
	const row = buildFileRow({ext, title, isFound, near, empty: name === "glb" ? null : "path_clear"});
	const line = name === "checker_config" ? el("p", {className: "hint"}) : null;

	/** Say under an empty checker config row what is checked without one. */
	function describe() {
		if (line) {
			line.textContent = state.model.source.checker_config ? "" : formatGeneralChecks(state.limbs);
		}
	}

	describe();
	const setting = buildSetting(tipName, row, state.model.source[name], async (path) => {
		await changeModel({[name]: path});
		describe();
		// The server may write the path another way.
		return state.model.source[name] ?? "";
	}, line);
	if (name === "glb") {
		row.setOff(OFF.model_file_stays);
	}
	return setting;
}

/** Build the Model tab. */
export function buildModel(root) {
	const {id, name} = state.model;
	root.append(
		buildSetting("form_name", buildText(), name, (text) => changeModel({name: text})),
		buildSetting("set_model_distance", buildNumber(DISTANCE), state.playerDistance, (playerDistance) => {
			saveModelChoices(id, {playerDistance});
			setState({playerDistance});
		}),
		el("h4", {textContent: "Files"}),
		...FILES.map(buildFile),
		el("h4", {textContent: "Limits for the audit"}),
		...buildLimits().rows,
		buildTestPoses(),
	);
}
