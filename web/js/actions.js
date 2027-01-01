// What the user can do to the open model: open it, change version, clip or comparison, and write notes.

import * as api from "./api.js";
import {isStepOpen, stepEnded} from "./history.js";
import {followJob, pollJobs, waitForJob} from "./jobs.js";
import {placesMark, readProps} from "./props.js";
import {readModelChoices} from "./settings.js";
import {baseOf, guarded, ownClip, setState, state, toSourceFrame, versionEntry, versionIdentity} from "./state.js";

/** Counts model and version changes, so an answer that arrives after a newer request is dropped. */
let openRequest = 0;

/** Counts comparison changes for the same reason. */
let compareRequest = 0;

/** How many models or versions are being opened now. */
let opening = 0;

/** The library's text when everything shown of it was last taken in by followLibrary, or null before that. */
let seenLibrary = null;

/** Read the list of models again. Returns it. */
export async function loadModels() {
	const models = await api.listModels();
	setState({models});
	return models;
}

/** Do something that opens a model or a version, which followLibrary then leaves alone. Returns what it returns. */
async function whileOpening(run) {
	opening += 1;
	try {
		return await run();
	}
	finally {
		opening -= 1;
	}
}

/**
 * Take in the library when its text is no longer the one that goes with what is shown, whoever changed it: read the models
 * again, and the open one with its waiting result and its props, without leaving the place in view. An open model that is
 * gone gives way to the first of the library, as on opening the app. Returns false when it is gone and no other is left.
 * The text counts as seen only once all of it is taken in, so a request that fails is made again at the next look. What the
 * person is opening always goes first.
 */
export async function followLibrary(library) {
	// Until the models have been read once there is nothing to bring up to date, and opening the app reads them.
	if (library === undefined || library === seenLibrary || state.models === null || opening > 0) {
		return true;
	}
	const request = openRequest;
	/** Whether the person has gone somewhere else meanwhile. The next look then starts over. */
	const isOvertaken = () => opening > 0 || request !== openRequest;
	const places = placesMark();
	const wasEmpty = state.models.length === 0;
	const models = await loadModels();
	if (isOvertaken()) {
		return true;
	}
	const open = state.model;
	if (!models.some((model) => model.id === open?.id)) {
		// With no model open and a library that was not empty, the first one could not be opened, and the page says why.
		const isWanted = models.length > 0 && (open !== null || wasEmpty);
		if (!isWanted || await openModel(models[0].id)) {
			seenLibrary = library;
		}
		return models.length > 0 || open === null;
	}

	const [model, pending, props] = await Promise.all([api.getModel(open.id), readPending(open.id), api.listProps(open.id)]);
	// Where a prop sits is newer here than in the answer while it is being placed.
	if (isOvertaken() || isStepOpen() || places === null || places !== placesMark()) {
		return true;
	}
	/** The files of the versions looked at or compared with, as one text. */
	const inView = (entry) => [state.version, state.otherVersion].map((number) => versionIdentity(entry, number)).join();
	if (inView(model) !== inView(state.model)) {
		// One of them is gone, or its number holds another file now, so everything about the model is read again.
		if (await openModel(open.id, {...currentPlace(), other: undefined})) {
			seenLibrary = library;
		}
		return true;
	}

	// Only what differs is written, so that nothing is drawn again, or emptied, for a change to another model.
	const patch = {};
	if (JSON.stringify(model) !== JSON.stringify(state.model)) {
		patch.model = model;
	}
	if (JSON.stringify(pending) !== JSON.stringify(state.pending)) {
		patch.pending = pending;
	}
	if (state.propsProblem !== null || JSON.stringify(props) !== JSON.stringify(state.props)) {
		Object.assign(patch, {props, propsProblem: null});
	}
	if (state.otherVersion === null) {
		patch.otherVersion = usualOther(model, state.version);
	}
	setState(patch);
	seenLibrary = library;
	return true;
}

/**
 * Open a model at a place. `place` is {version?, clip?, frame?, other?, range?, wholeClip?}; whatever is missing falls back to the
 * model's current version, its first clip, frame 0 and no comparison. An AI result that waits for a decision is opened
 * instead when `place` names no clip or has `result: true`. Returns whether it is shown: something opened later goes first.
 */
export function openModel(modelId, place = {}) {
	return whileOpening(() => readModel(modelId, place));
}

/** Read a model and show it at a place, as openModel says. */
async function readModel(modelId, place) {
	const request = ++openRequest;
	const answers = [api.getModel(modelId), api.listNotes(modelId), readPending(modelId), readProps(modelId)];
	const [model, notes, pending, props] = await Promise.all(answers);
	if (request !== openRequest) {
		return false;
	}

	const toResult = pending !== null && (place.result || place.clip === undefined);
	const target = toResult ? pendingPlace(notes, pending) : place;
	const known = model.versions.some((version) => version.n === target.version);
	const version = known ? target.version : model.current;
	const playerDistance = readModelChoices(modelId).playerDistance ?? state.page.playerDistance;
	return showVersion(model, version, {model, notes, pending, playerDistance, ...props, message: null}, target);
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
	if (edit?.kind === "events") {
		return edit.moves[0]?.[1];
	}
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
	await whileOpening(() => showVersion(state.model, place.version, {message: null}, place));
}

/** Load a version's clips, then switch the whole page to it in one change together with `patch`. Returns whether it did. */
async function showVersion(model, version, patch, place) {
	const request = ++openRequest;
	const answer = await api.getClips(model.id, version);
	const {fps, clips, bone_sets: boneSets = null} = answer;
	const {parts: limbParts = null, limbs = null, events_unmatched: eventsUnmatched = null} = answer;
	if (request !== openRequest) {
		return false;
	}

	const others = otherVersions(model, version);
	const usual = usualOther(model, version);
	const compare = place.other !== undefined && others.length > 0;
	const otherVersion = others.includes(place.other) ? place.other : usual;
	// While comparing, a clip only the other version has may still be the selected one.
	const otherClips = compare ? (await api.getClips(model.id, otherVersion)).clips : [];
	if (request !== openRequest) {
		return false;
	}

	// What is being dragged belongs to the clip in view, which stays until the drag has ended.
	await stepEnded();
	if (request !== openRequest) {
		return false;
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
		limbParts,
		limbs,
		eventsUnmatched,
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
	return true;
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
		await stepEnded();
		if (request !== compareRequest || opened !== openRequest) {
			return;
		}
		const clipName = state.clips.some((clip) => clip.name === state.clipName) ? state.clipName : state.clips[0]?.name;
		setState({compare: false, otherClips: [], clipName: clipName ?? null});
		return;
	}

	const {clips} = await whileOpening(() => api.getClips(state.model.id, otherVersion));
	await stepEnded();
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

/** Select a clip from its first frame. Playback carries on if it was running. During a drag the clip stays. */
export function selectClip(name) {
	if (name !== state.clipName && !isStepOpen()) {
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

/** Add a version from the form's fields and show it, if `isWanted` still says so once it is there. */
export async function addVersion(fields, _say, isWanted) {
	const {id} = state.model;
	const {version} = await api.addVersion(id, fields);
	if (isWanted() && state.model?.id === id) {
		await openAddedVersion(version);
	}
	else {
		await loadModels();
	}
}

/** Show a version that was just added, on the clip in view and without a comparison beside it. */
async function openAddedVersion(version) {
	await openModel(state.model.id, {...currentPlace(), version, other: undefined});
	await loadModels();
	setState({message: {text: `Version ${version} added`, error: false}});
	// The server compares a new version in a job of its own.
	await pollJobs();
}

/** The checks started from this page that have not ended, as {model, version} by job id. */
const checks = new Map();

/** Start the checker on the version in view, on the named clips or on all, and follow its job. */
export async function checkClips(names) {
	const {model, version} = state;
	const {job} = await api.runChecks(model.id, version, names);
	checks.set(job, {model, version});
	await followJob(job);
}

/** Take in the faults that a check has found, and say how many clips were checked and what was found on them. */
export async function takeCheck(job) {
	if (job.model === state.model?.id) {
		await guarded(loadFaults);
	}
	const {result} = await api.getJob(job.id);
	const check = checks.get(job.id);
	checks.delete(job.id);
	if (!check) {
		// It was started before this page was loaded, so the checker's own words have to do.
		setState({message: {text: `${job.title}: ${result.summary}`, error: false}});
		return;
	}
	const {model, version} = check;
	const {clips: faults} = await api.getFaults(model.id, version);
	const {clips} = result;
	const counts = clips.map((name) => faults[name]?.length ?? 0).filter((count) => count > 0);
	const isInView = state.model?.id === model.id && state.version === version;
	const where = isInView ? "" : `${model.name}, version ${version}: `;
	setState({message: {text: `${where}${describeCheck(clips, counts)}`, error: false}});
}

/** Say what a check has found. `clips` are the names it looked at, and `counts` the faults of each clip that has any. */
function describeCheck(clips, counts) {
	const what = clips.length === 1 ? clips[0] : `${clips.length} clips`;
	if (counts.length === 0) {
		return `${what} checked: no faults`;
	}
	if (clips.length === 1) {
		return `${what} checked: ${counts[0]} ${counts[0] === 1 ? "fault" : "faults"}`;
	}
	return `${what} checked: faults on ${counts.length} of them`;
}

/** Make the version in view the one that edits start from. */
export async function makeCurrent() {
	await changeModel({current: state.version});
}

/** Change the words after a version's number. */
export async function labelVersion(version, label) {
	takeModel(await api.renameVersion(state.model.id, version.n, label));
	await loadModels();
}

/** Change the open model's name or files. */
export async function changeModel(fields) {
	takeModel(await api.updateModel(state.model.id, fields));
	await loadModels();
}

/** Take in a changed model, unless another one was opened while the change was made. */
function takeModel(model) {
	if (state.model?.id === model.id) {
		setState({model});
	}
}

/**
 * Add a model from the form's fields and open it, if `isWanted` still says so once it is there. A file that is no GLB goes
 * through Blender first; `say` is then told that this takes a moment.
 */
export async function addModel(fields, say, isWanted = () => true) {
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
	if (isWanted()) {
		await openModel(modelId);
	}
	else {
		setState({message: {text: `${fields.name} was added. Open it in the model picker.`, error: false}});
	}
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
