// Props: things such as swords that are shown on the model's bones, and which of them show when.

import * as api from "./api.js";
import {readModelChoices, saveModelChoices} from "./settings.js";
import {ownClip, setState, showError, shownClip, state} from "./state.js";

/** How far a model's measure may be from meters for a prop to be taken as it is, as a part of it. */
const SAME_MEASURE = 1e-3;

/** How many changes of a prop's place are being sent, how many there have been, and the end of the last one. */
let sending = 0;
let changes = 0;
let lastSent = Promise.resolve();

/** The things the clips' events name, and the clips they were read from. */
let named = {clips: null, things: new Set()};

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

/** Every thing that the events of any clip name. They are read once for each set of clips, because every picture asks. */
function namedThings() {
	if (named.clips !== state.clips) {
		const things = state.clips.flatMap(({props}) => [
			...Object.values(props?.start ?? {}),
			...(props?.changes ?? []).map((change) => change.prop),
		]);
		named = {clips: state.clips, things: new Set(things.filter((thing) => thing !== null))};
	}
	return named.things;
}

/** The prop being placed by hand, or undefined. */
export function placedProp() {
	return state.placing ? state.props.find((prop) => prop.id === state.placing.id) : undefined;
}

/**
 * The props that show at a frame of the selected clip, in that clip's own timing. Only events that say what a prop's bone
 * holds, and that know the prop's group, can hide it; the one being placed always shows.
 */
export function visibleProps(frame) {
	const held = heldAt(ownClip() ?? shownClip(), frame);
	return state.props.filter((prop) => {
		const mode = propMode(prop);
		if (mode !== "auto" || prop.id === state.placing?.id) {
			return mode !== "hidden" || prop.id === state.placing?.id;
		}
		return !(prop.bone in held) || !namedThings().has(prop.group) || held[prop.bone] === prop.group;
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

/**
 * Add a prop from the form's fields {name, glb, bone, group?}. It sits exactly on the bone, at its real size: the bones of
 * many models are not measured in meters, and would shrink or stretch it.
 */
export async function addProp(fields) {
	const size = 1 / (state.rig?.scale || 1);
	const matrix = [[size, 0, 0, 0], [0, size, 0, 0], [0, 0, size, 0], [0, 0, 0, 1]];
	await api.addProp(state.model.id, Math.abs(size - 1) > SAME_MEASURE ? {...fields, matrix} : fields);
	await reloadProps();
}

/** Show a prop at another place on its bone. `matrix` is four rows of four numbers, and is not kept yet. */
export function showMatrix(id, matrix) {
	changes += 1;
	setState({props: state.props.map((prop) => (prop.id === id ? {...prop, matrix} : prop))});
}

/** Show a prop at another place on its bone and keep it there. When that fails, it goes back to where it is kept. */
export function putMatrix(id, matrix) {
	const modelId = state.model.id;
	showMatrix(id, matrix);
	sending += 1;
	// One after the other, so that the last one is what stays.
	lastSent = lastSent.then(async () => {
		try {
			await api.changeProp(modelId, id, {matrix});
		}
		catch (error) {
			showError(error);
			if (state.model?.id === modelId) {
				await reloadProps().catch(console.error);
			}
		}
		sending -= 1;
		changes += 1;
	});
}

/** A mark of where the props are now, which differs once one was placed elsewhere, or null while that is being sent. */
export function placesMark() {
	return sending > 0 ? null : changes;
}

/** Resolves once every change of a prop's place that has been made so far is sent. */
export function placesSent() {
	return lastSent;
}

/** Make the props the events file places, from {<name>: <GLB path>}, or without that from every file that was found. */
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
	const groups = new Set(state.props.map((prop) => prop.group));
	return [...namedThings()].filter((name) => !groups.has(name)).sort();
}
