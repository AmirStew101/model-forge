// The selection: which parts (bones) and which frames the developer means to edit.
//
// Parts are kept in state.parts under the GLB's own names. The frames are state.range when a section is marked, the
// whole clip when state.wholeClip is set, and otherwise the frame showing.

import {currentFrame, setState, state, toSourceFrame, watch} from "./state.js";

/** The kinds of clip that move only some bones, in the order their groups are shown. */
const KIND_GROUPS = [["face", "Face"], ["upper_body", "Upper body"], ["legs", "Legs"]];

/**
 * The bones that belong to a kind of clip: those the events file lists for it, or, when it lists none for any kind,
 * those that the clips of this kind move.
 */
export function kindBones(kind) {
	if (state.boneSets) {
		return new Set(state.boneSets[kind] ?? []);
	}
	const bones = new Set();
	for (const clip of state.clips) {
		if (clip.kind === kind) {
			(state.rig?.keyed[clip.name] ?? []).forEach((name) => bones.add(name));
		}
	}
	return bones;
}

/**
 * The model's bones in groups, as [{title, bones: [{name, depth}]}]. `depth` counts the bones above one in its group.
 * A model whose clips and events name no kinds has one group.
 */
export function partGroups() {
	if (!state.rig) {
		return [];
	}
	const groups = KIND_GROUPS.map(([kind, title]) => ({title, names: kindBones(kind)}));
	const taken = new Set();
	const filled = groups.map(({title, names}) => {
		const own = state.rig.bones.filter(({name}) => names.has(name) && !taken.has(name));
		own.forEach(({name}) => taken.add(name));
		return {title, bones: own};
	});
	const rest = state.rig.bones.filter(({name}) => !taken.has(name));
	filled.push({title: taken.size > 0 ? "Other" : "Skeleton", bones: rest});
	return filled.filter(({bones}) => bones.length > 0).map(({title, bones}) => ({title, bones: withDepth(bones)}));
}

/** Give each bone of a group its depth among the others of the group. */
function withDepth(bones) {
	const depths = new Map();
	return bones.map(({name, parent}) => {
		const depth = depths.has(parent) ? depths.get(parent) + 1 : 0;
		depths.set(name, depth);
		return {name, depth};
	});
}

/** A bone and every bone below it. */
export function withChildren(name) {
	const found = new Set([name]);
	// The bones are listed from the root down, so a parent always comes before its children.
	for (const bone of state.rig.bones) {
		if (found.has(bone.parent)) {
			found.add(bone.name);
		}
	}
	return [...found];
}

/** Select these parts and no others. */
export function selectParts(names) {
	setState({parts: [...new Set(names)], tintMesh: null});
}

/** Add parts to the selection. The last one gets the handle when posing. */
export function addParts(names) {
	selectParts([...state.parts.filter((name) => !names.includes(name)), ...names]);
}

/** Add a part, or take it out when it is already selected. */
export function togglePart(name) {
	if (state.parts.includes(name)) {
		selectParts(state.parts.filter((entry) => entry !== name));
	}
	else {
		addParts([name]);
	}
}

/** Forget the parts and the frames. */
export function clearSelection() {
	setState({parts: [], range: null, wholeClip: false, faultFilter: false});
}

/** The selected frames in the version's own timing as [first, last], or [null, null] for the whole clip. */
export function selectedFrames() {
	if (state.wholeClip) {
		return [null, null];
	}
	const frames = state.range ?? [currentFrame(), currentFrame()];
	return frames.map((frame) => Math.round(toSourceFrame(frame)));
}

/** Say the parts in a few words, such as "jaw, head" or "jaw, head and 5 more". */
export function describeParts(names, most = 3) {
	if (names.length <= most) {
		return names.join(", ");
	}
	return `${names.slice(0, most).join(", ")} and ${names.length - most} more`;
}

/** Keep the selection sensible: marking frames ends "whole clip", and bones the model lacks are dropped. */
export function followSelection() {
	watch(["range"], () => {
		if (state.range !== null) {
			setState({wholeClip: false});
		}
	});
	watch(["clipName"], () => setState({wholeClip: false}));
	watch(["rig"], () => {
		const known = new Set(state.rig?.bones.map(({name}) => name));
		if (state.rig && state.parts.some((name) => !known.has(name))) {
			selectParts(state.parts.filter((name) => known.has(name)));
		}
	});
	watch(["parts"], () => {
		if (state.parts.length === 0) {
			setState({faultFilter: false});
		}
	});
}
