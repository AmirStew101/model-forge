// What the user can do to the open model: open it, change version, clip or comparison, and write notes.

import * as api from "./api.js";
import {followJob, pollJobs, waitForJob} from "./jobs.js";
import {readProps} from "./props.js";
import {readModelChoices} from "./settings.js";
import {baseOf, guarded, ownClip, setState, state, toSourceFrame, versionEntry} from "./state.js";

/** Counts model and version changes, so an answer that arrives after a newer request is dropped. */
let openRequest = 0;

/** Counts comparison changes for the same reason. */
let compareRequest = 0;

/** Read the library again. Returns the models. */
export async function loadModels() {
	const models = await api.listModels();
	setState({models});
	return models;
}

/**
 * Open a model at a place. `place` is {version?, clip?, frame?, other?, range?, wholeClip?}; whatever is missing falls back to the
 * model's current version, its first clip, frame 0 and no comparison. An AI result that waits for a decision is opened
 * instead when `place` names no clip or has `result: true`.
 */
export async function openModel(modelId, place = {}) {
	const request = ++openRequest;
	const answers = [api.getModel(modelId), api.listNotes(modelId), readPending(modelId), readProps(modelId)];
	const [model, notes, pending, props] = await Promise.all(answers);
	if (request !== openRequest) {
		return;
	}

	const toResult = pending !== null && (place.result || place.clip === undefined);
	const target = toResult ? pendingPlace(notes, pending) : place;
	const known = model.versions.some((version) => version.n === target.version);
	const version = known ? target.version : model.current;
	const playerDistance = readModelChoices(modelId).playerDistance ?? state.page.playerDistance;
	await showVersion(model, version, {model, notes, pending, playerDistance, ...props, message: null}, target);
}

/** Read the result that waits, or null. An app too old to have results has none, and the model opens all the same. */
async function readPending(modelId) {
	try {
		return await api.getPending(modelId);
	}
	catch (error) {
		if (error.isOlderApp) {
			return null;
		}
		throw error;
	}
}

/** The first frame an edit made by hand changes, or undefined when there is no edit or it is on the whole clip. */
function firstEdited(edit) {
	if (edit?.kind === "pose") {
		return edit.span.frame ?? edit.span.start;
	}
	return edit?.anchors.find(([from, to]) => from !== to)?.[1];
}

/** Place that shows a waiting result beside the version it was made from, on its note's frame or its first new one. */
export function pendingPlace(notes, pending) {
	if (pending.clip === null) {
		// A result about the model itself is looked at wherever the user is.
		return {...currentPlace(), version: pending.version, other: pending.base};
	}
	const note = notes.find((entry) => entry.id === pending.note);
	const frame = note?.frame_start ?? firstEdited(pending.edit) ?? 0;
	return {version: pending.version, other: pending.base, clip: pending.clip, frame};
}

/** The place in view, in the form openModel takes. Its frame is in the version's own timing. */
export function currentPlace() {
	const place = {version: state.version, clip: state.clipName, frame: toSourceFrame(state.time * state.fps)};
	if (state.compare) {
		place.other = state.otherVersion;
	}
	return place;
}

/** Show another version of the open model, keeping the clip and the frame. */
export async function openVersion(version) {
	await openPlace({...currentPlace(), version});
}

/** Show another place of the open model. */
export async function openPlace(place) {
	await showVersion(state.model, place.version, {message: null}, place);
}

/** Load a version's clips, then switch the whole page to it in one change together with `patch`. */
async function showVersion(model, version, patch, place) {
	const request = ++openRequest;
	const {fps, clips, bone_sets: boneSets = null} = await api.getClips(model.id, version);
	if (request !== openRequest) {
		return;
	}

	const others = otherVersions(model, version);
	const usual = usualOther(model, version);
	const compare = place.other !== undefined && others.length > 0;
	const otherVersion = others.includes(place.other) ? place.other : usual;
	// While comparing, a clip only the other version has may still be the selected one.
	const otherClips = compare ? (await api.getClips(model.id, otherVersion)).clips : [];
	if (request !== openRequest) {
		return;
	}

	const matching = [...clips, ...otherClips].filter((entry) => entry.name === place.clip);
	const clip = matching[0];
	const frame = Math.min(place.frame ?? 0, Math.max(0, ...matching.map((entry) => entry.frames)));
	setState({
		...patch,
		version,
		fps,
		clips,
		boneSets,
		compare,
		otherVersion,
		otherClips,
		clipName: clip?.name ?? clips[0]?.name ?? null,
		time: frame / fps,
		playing: state.playing && clip !== undefined,
		range: clip ? place.range ?? null : null,
		wholeClip: clip !== undefined && place.wholeClip === true,
		faults: null,
		comparison: null,
		audit: null,
		tintMesh: null,
		// A model without clips is there to be looked at as a mesh.
		...(clips.length === 0 ? {tab: "model"} : {}),
	});
	guarded(loadFaults);
	guarded(loadUsualComparison);
}

/** Version to compare with when none is named: the one it was made from, or else the highest that is not waiting. */
function usualOther(model, version) {
	const others = otherVersions(model, version);
	const base = baseOf(model.versions.find((entry) => entry.n === version));
	if (others.includes(base)) {
		return base;
	}
	const accepted = others.filter((number) => !isPending(model.versions.find((entry) => entry.n === number)));
	return accepted[0] ?? others[0] ?? null;
}

/** Whether a version is an AI result that waits for a decision. */
export function isPending(version) {
	return version.status === "pending";
}

/** Numbers of every version but `version`, highest first. */
export function otherVersions(model, version) {
	const numbers = model.versions.map((entry) => entry.n).filter((number) => number !== version);
	return numbers.sort((first, second) => second - first);
}

/** Read the checker's faults for the version in view. */
export async function loadFaults() {
	const opened = openRequest;
	const faults = await api.getFaults(state.model.id, state.version);
	if (opened === openRequest) {
		setState({faults});
	}
}

/** Compare the version in view when that is wanted: the first was made from no other, so only when side by side. */
export async function loadUsualComparison() {
	if (baseOf(versionEntry(state.version)) !== null || state.compare) {
		await loadComparison();
	}
}

/** Read what differs between the version in view and the other one. */
async function loadComparison() {
	const {model, version, otherVersion} = state;
	const opened = openRequest;
	if (otherVersion === null) {
		return;
	}

	const comparison = await api.compareVersions(model.id, version, otherVersion);
	if (opened === openRequest && state.otherVersion === otherVersion) {
		setState({comparison});
	}
}

/** Turn the side by side view on against `otherVersion`, or off when it is null. */
export async function setCompare(otherVersion) {
	const request = ++compareRequest;
	const opened = openRequest;
	if (otherVersion === null) {
		const clipName = state.clips.some((clip) => clip.name === state.clipName) ? state.clipName : state.clips[0]?.name;
		setState({compare: false, otherClips: [], clipName: clipName ?? null});
		return;
	}

	const {clips} = await api.getClips(state.model.id, otherVersion);
	if (request !== compareRequest || opened !== openRequest) {
		return;
	}

	const sameVersion = otherVersion === state.otherVersion;
	setState({
		compare: true,
		otherVersion,
		otherClips: clips,
		comparison: sameVersion ? state.comparison : null,
	});
	if (state.comparison === null) {
		await loadComparison();
	}
}

/** Select a clip from its first frame. Playback carries on if it was running. */
export function selectClip(name) {
	if (name !== state.clipName) {
		setState({clipName: name, time: 0, range: null});
	}
}

/** Select a clip that only the other version has, which needs the side by side view. */
export async function selectRemovedClip(name) {
	await setCompare(state.otherVersion);
	selectClip(name);
}

/** Look for a new source file and show it when there is one. */
export async function checkForNewFile() {
	const {changed, version} = await api.refreshModel(state.model.id);
	if (!changed) {
		setState({message: {text: "No new file", error: false}});
		return;
	}

	await openAddedVersion(version);
}

/** Add a version from the form's fields and show it. */
export async function addVersion(fields) {
	const {version} = await api.addVersion(state.model.id, fields);
	await openAddedVersion(version);
}

/** Show a version that was just added, on the clip in view and without a comparison beside it. */
async function openAddedVersion(version) {
	await openModel(state.model.id, {...currentPlace(), version, other: undefined});
	setState({message: {text: `Version ${version} added`, error: false}});
	// The server compares a new version in a job of its own.
	await pollJobs();
}

/** Start the checker on the version in view, on the named clips or on all, and follow its job. */
export async function checkClips(names) {
	const {job} = await api.runChecks(state.model.id, state.version, names);
	await followJob(job);
}

/** Make the version in view the one that edits start from. */
export async function makeCurrent() {
	await changeModel({current: state.version});
}

/** Change the words after a version's number. */
export async function labelVersion(version, label) {
	setState({model: await api.renameVersion(state.model.id, version.n, label)});
}

/** Change the open model's name or files. */
export async function changeModel(fields) {
	const model = await api.updateModel(state.model.id, fields);
	setState({model});
	await loadModels();
}

/**
 * Add a model from the form's fields and open it. A file that is no GLB goes through Blender first; `say` is then told
 * that this takes a moment.
 */
export async function addModel(fields, say) {
	const answer = await api.addModel(fields);
	let modelId = answer.id;
	if (answer.job) {
		say("Blender is bringing the file in. This takes a moment.");
		const job = await waitForJob(answer.job);
		if (job.status !== "done") {
			throw new Error(job.error ?? "The file could not be brought in.");
		}
		modelId = job.model;
	}
	await loadModels();
	await openModel(modelId);
}

/**
 * Write a note on the selected clip and parts, on `frames` as [first, last]; both null mean the whole clip. With
 * `onModel` it is about the model itself.
 */
export async function addNote(text, frames, onModel = false) {
	const modelId = state.model.id;
	const note = await api.addNote(modelId, {
		clip: onModel ? null : state.clipName,
		// A clip only the other version has is noted on that version.
		version: onModel || ownClip() ? state.version : state.otherVersion,
		frame_start: frames[0],
		frame_end: frames[1],
		text,
		scope: state.parts.length > 0 && !onModel ? {bones: state.parts} : {},
	});
	if (state.model.id === modelId) {
		setState({notes: [...state.notes, note], range: null});
	}
}

/** Change some fields of a note. */
export async function changeNote(noteId, fields) {
	const updated = await api.updateNote(state.model.id, noteId, fields);
	setState({notes: state.notes.map((note) => (note.id === noteId ? updated : note))});
}

/** Delete a note for good. */
export async function removeNote(noteId) {
	await api.deleteNote(state.model.id, noteId);
	setState({notes: state.notes.filter((note) => note.id !== noteId)});
}
