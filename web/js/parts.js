// The selection: which parts (bones) and which frames the developer means to edit.
//
// Parts are kept in state.parts under the GLB's own names. The frames are state.range when a section is marked, the
// whole clip when state.wholeClip is set, and otherwise the frame showing.

import {isStepOpen, withoutStep} from "./history.js";
import {mainOf, restOfBody, topsOf, withAllBelow} from "./skeleton.js";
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
 * A model whose clips and events name no kinds is grouped by its limbs, and has one group when none were found.
 */
export function partGroups() {
	if (!state.rig) {
		return [];
	}
	let groups = KIND_GROUPS.map(([kind, title]) => ({title, names: kindBones(kind)}));
	if (groups.every(({names}) => names.size === 0)) {
		groups = (state.limbParts ?? []).map(({title, bones}) => ({title, names: new Set(bones)}));
	}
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

/** The model's bones, or none while it is loading. */
const bones = () => state.rig?.bones ?? [];

/** These parts and every part below them, to the tips. */
export function withPartsBelow(names) {
	return withAllBelow(bones(), names);
}

/** The parts above these: the rest of the body, without what is below them. */
export function partsAbove(names) {
	return restOfBody(bones(), names);
}

/** Those of these parts that none of the others carries: the ones a pose changes, while the rest go along. */
export function topParts(names = state.parts) {
	return topsOf(bones(), names);
}

/** The selected part that leads the others when posing: the one selected first, or the topmost one that carries it. */
export function mainPart() {
	return mainOf(bones(), state.parts);
}

/** Select these parts and no others. During a drag nothing happens, because the drag works on those it began with. */
export function selectParts(names) {
	if (isStepOpen()) {
		return;
	}
	setState({parts: [...new Set(names)], tintMesh: null});
}

/** Add parts to the selection. The one selected first stays first, because it leads the others when posing. */
export function addParts(names) {
	selectParts([...state.parts, ...names]);
}

/** Select every part below these as well. */
export function selectBelow(names = state.parts) {
	selectParts(withPartsBelow(names));
}

/** Select the parts above these instead of them. */
export function selectAbove(names = state.parts) {
	selectParts(partsAbove(names));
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

/** Forget the parts and the frames, but not during a drag. */
export function clearSelection() {
	if (isStepOpen()) {
		return;
	}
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
			withoutStep(() => selectParts(state.parts.filter((name) => known.has(name))));
		}
	});
	watch(["parts"], () => {
		if (state.parts.length === 0) {
			setState({faultFilter: false});
		}
	});
}
