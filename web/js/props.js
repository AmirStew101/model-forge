// Props: things such as swords that are shown on the model's bones, and which of them show when.

import * as api from "./api.js";
import {readModelChoices, saveModelChoices} from "./settings.js";
import {ownClip, setState, shownClip, state} from "./state.js";

/** The ways a prop can be shown: as the clip's events say, always, or never. */
export const PROP_MODES = ["auto", "shown", "hidden"];

/** How a prop is shown. */
export function propMode(prop) {
	return state.propModes[prop.id] ?? "auto";
}

/** Choose how some props are shown, and keep it for this model. */
export function setPropModes(props, mode) {
	const propModes = {...state.propModes};
	props.forEach((prop) => {
		propModes[prop.id] = mode;
	});
	saveModelChoices(state.model.id, {propModes});
	setState({propModes});
}

/** What each bone holds at a frame of a clip, by bone, as its events say. Empty when they say nothing. */
function heldAt(clip, frame) {
	const held = {...clip?.props?.start};
	for (const change of clip?.props?.changes ?? []) {
		if (change.frame <= frame) {
			held[change.bone] = change.prop;
		}
	}
	return held;
}

/** The props that show at a frame of the selected clip, in that clip's own timing. */
export function visibleProps(frame) {
	const held = heldAt(ownClip() ?? shownClip(), frame);
	return state.props.filter((prop) => {
		const mode = propMode(prop);
		return mode === "shown" || (mode === "auto" && held[prop.bone] === prop.group);
	});
}

/**
 * Read a model's props and how they were last shown, as fields for the state. When they cannot be read the model opens
 * all the same, and `propsProblem` says why there are none.
 */
export async function readProps(modelId) {
	const propModes = readModelChoices(modelId).propModes ?? {};
	try {
		return {props: await api.listProps(modelId), propModes, propsProblem: null};
	}
	catch (error) {
		return {props: [], propModes, propsProblem: error.message};
	}
}

/** Read the props again after they were changed. */
async function reloadProps() {
	setState({props: await api.listProps(state.model.id), propsProblem: null});
}

/** Add a prop from the form's fields {name, glb, bone, group?}. */
export async function addProp(fields) {
	await api.addProp(state.model.id, fields);
	await reloadProps();
}

/** Make the props the events file places, from {<name>: <GLB path>}. */
export async function addPropsFromEvents(files) {
	await api.addPropsFromEvents(state.model.id, files);
	await reloadProps();
}

/** Change a prop's {bone?, group?}. */
export async function changeProp(prop, fields) {
	await api.changeProp(state.model.id, prop.id, fields);
	await reloadProps();
}

/** Take a prop off the model. */
export async function removeProp(prop) {
	await api.removeProp(state.model.id, prop.id);
	await reloadProps();
}

/** Names of the things the clips hold that have no prop yet. */
export function missingProps() {
	const named = new Set();
	for (const {props} of state.clips) {
		Object.values(props?.start ?? {}).forEach((name) => named.add(name));
		(props?.changes ?? []).forEach((change) => named.add(change.prop));
	}
	named.delete(null);
	state.props.forEach((prop) => named.delete(prop.group));
	return [...named].sort();
}
