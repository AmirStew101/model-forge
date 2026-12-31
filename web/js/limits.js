// The limits the audit measures a model against. They are set in Settings and in the Model tab on the right.

import {changeModel} from "./actions.js";
import {buildNumber, buildSetting} from "./controls.js";
import {state} from "./state.js";

/** The limits: the API's name, whose description is budget_<name>, and how its number goes. */
const LIMITS = [
	["triangles", {min: 1, step: 1000, placeholder: "No limit"}],
	["texture", {min: 1, step: 256, unit: "px", placeholder: "No limit"}],
	["influences", {min: 1, step: 1, placeholder: "No limit"}],
];

/** Build the rows of the limits. Returns {rows, refresh}; `refresh` shows the open model's limits again. */
export function buildLimits() {
	const controls = LIMITS.map(([name, bounds]) => [name, buildNumber(bounds)]);
	const rows = controls.map(([name, control]) => (
		buildSetting(`budget_${name}`, control, state.model?.budgets?.[name], async (value) => {
			await changeModel({budgets: {...state.model.budgets, [name]: value}});
		})
	));

	/** Show what the open model has. */
	function refresh() {
		controls.forEach(([name, control]) => control.write(state.model.budgets?.[name]));
	}
	return {rows, refresh};
}
