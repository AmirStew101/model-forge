// What the app needs on this PC and whether it is there: reading the checks, and the first steps with a model.

import * as api from "./api.js";
import {loadModels, openModel} from "./actions.js";
import {setState, state} from "./state.js";

/** Read the checks again. */
export async function loadSetup() {
	const setup = await api.getSetup();
	setState({setup});
	return setup;
}

/**
 * Whether the panel should open by itself. The server says so in `show`: on a first run, and later only when
 * something the app cannot do without has gone missing since the panel was last closed with "Done".
 */
export function needsSetup() {
	if (state.setup === null) {
		return false;
	}
	return state.setup.show ?? (!state.setup.ready || state.setup.first_run);
}

/** How many things the app cannot do without are missing now. */
export function neededCount() {
	return state.setup?.needed ?? 0;
}

/** Add the sample model if it is not there yet, open it and play it. */
export async function openSample() {
	const model = await api.addSample();
	await loadModels();
	await openModel(model.id);
	setState({
		playing: true,
		message: {text: "This is the sample. Space stops and starts it.", error: false},
	});
}
