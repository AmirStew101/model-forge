// The audit of a version: measuring its meshes, textures and skin, and reading what was found.

import * as api from "./api.js";
import {followJob} from "./jobs.js";
import {guarded, setState, state, watch} from "./state.js";

/** Read the audit of the version in view. */
async function loadAudit() {
	const {model, version} = state;
	// The tab shows why it could not be read, in the place of what was measured.
	const audit = await api.getAudit(model.id, version).catch((error) => ({ran: false, problem: error.message}));
	if (state.model?.id === model.id && state.version === version) {
		setState({audit});
	}
}

/** Measure the version in view. */
export async function runAudit() {
	const {job} = await api.runAudit(state.model.id, state.version);
	await followJob(job);
}

/** Take in an audit that has ended. The model says more after it: how its Blender file compares with its GLB. */
export async function takeAudit() {
	const {id} = state.model;
	const model = await api.getModel(id);
	if (state.model.id === id) {
		setState({model});
		await loadAudit();
	}
}

/** Read the audit when the Model tab comes to show it. */
export function followAudit() {
	watch(["tab", "version", "audit"], () => {
		if (state.tab === "model" && state.audit === null && state.model) {
			guarded(loadAudit);
		}
	});
}
