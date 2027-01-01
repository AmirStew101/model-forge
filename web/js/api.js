// Every request to the back end, one function per endpoint.

import {setState, state} from "./state.js";
import {OFF} from "./tips_text.js";

/** What the app answers for an address it does not have, which tells that from a thing it cannot find. */
const NO_SUCH_ADDRESS = "There is nothing at this address.";

/**
 * The error for something this page can do and the app behind it cannot, because the app was started before an update. The
 * bar in update_bar.js says so too, whatever becomes of the error.
 */
function olderAppError() {
	setState({update: state.update ?? "old"});
	return Object.assign(new Error(OFF.older_app), {isOlderApp: true});
}

/**
 * Send one request and return the parsed JSON.
 * Throws an Error whose message is the back end's own plain sentence, or a short one when there is none, and whose
 * `status` is the HTTP status. For an address the app does not have, the error has `isOlderApp`.
 */
async function request(method, path, body) {
	// A rejected version's number is used again, so an answer kept by the browser could be about another file.
	const options = {method, cache: "no-store"};
	if (body !== undefined) {
		options.headers = {"Content-Type": "application/json"};
		options.body = JSON.stringify(body);
	}

	let response;
	try {
		response = await fetch(`/api${path}`, options);
	}
	catch {
		throw new Error("Model Forge is not answering. If it stays so, close this window and open it again.");
	}

	// A body that is not JSON is only expected on an empty success or a server crash page.
	const data = await response.json().catch(() => null);
	if (response.status === 405 || (response.status === 404 && (data?.error ?? NO_SUCH_ADDRESS) === NO_SUCH_ADDRESS)) {
		throw olderAppError();
	}
	if (!response.ok) {
		const error = new Error(data?.error ?? `The server answered with error ${response.status}.`);
		throw Object.assign(error, {status: response.status});
	}
	return data;
}

/** Path of a model, with its id made safe for a URL. */
function modelPath(modelId) {
	return `/models/${encodeURIComponent(modelId)}`;
}

/** Path of one version of a model. */
function versionPath(modelId, version) {
	return `${modelPath(modelId)}/versions/${version}`;
}

/** List every model in the library. */
export const listModels = () => request("GET", "/models");

/**
 * Add a model. `fields` is {name, glb, blend, events, checker_config} with absolute paths, and "" for a file the model is
 * to have none of. Returns the model, or {job} when `glb` names a file that Blender has to bring in first.
 */
export const addModel = (fields) => request("POST", "/models", fields);

/** Read which files lie beside a model's file: {blend, events, checker_config, physics_config}, each a path or null. */
export const filesBeside = (glb) => request("GET", `/beside?${new URLSearchParams({glb})}`);

/** Read one model with its versions. */
export const getModel = (modelId) => request("GET", modelPath(modelId));

/**
 * Change a model's {current?, name?, budgets?, test_poses?, game?, props_folder?} or one of its files. Returns the model. An app that does
 * not know a field leaves it out without a word, so the answer has to have it.
 */
export async function updateModel(modelId, fields) {
	const model = await request("PATCH", modelPath(modelId), fields);
	if (Object.keys(fields).some((name) => !(name in model) && !(name in model.source))) {
		throw olderAppError();
	}
	return model;
}

/** Ask for a new version when the source file has changed. Returns {changed, version?}. */
export const refreshModel = (modelId) => request("POST", `${modelPath(modelId)}/refresh`);

/** Add a version from any file. `fields` is {glb, events?, label?} with absolute paths. Returns {version}. */
export const addVersion = (modelId, fields) => request("POST", `${modelPath(modelId)}/versions`, fields);

/** Read the clips of a version. Returns {fps, clips, bone_sets, parts, limbs, events_unmatched}. */
export const getClips = (modelId, version) => request("GET", `${versionPath(modelId, version)}/clips`);

/** Compare a version with another one. Returns {same, changed, added, removed}, seen from `version`. */
export const compareVersions = (modelId, version, other) => (
	request("GET", `${versionPath(modelId, version)}/compare/${other}`)
);

/** Start the checker on a version, on the named clips or on all of them. Returns {job}. */
export const runChecks = (modelId, version, clips) => (
	request("POST", `${versionPath(modelId, version)}/check`, clips ? {clips} : {})
);

/** Change the label of a version. Returns the model. */
export const renameVersion = (modelId, version, label) => request("PATCH", versionPath(modelId, version), {label});

/**
 * Read the server's settings, with `found`, whether each path is there, and `choices`, the lists for the AI's model and
 * effort. `again` names an AI program that is looked at afresh first.
 */
export const getSettings = (again = "") => (
	request("GET", again ? `/settings?again=${encodeURIComponent(again)}` : "/settings")
);

/** Change some of the server's settings. Returns all of them. */
export const putSettings = (fields) => request("PUT", "/settings", fields);

/** Do a step an AI program needs, which opens a window. Returns {text}: what opened and what to do there. */
export const doAiStep = (provider, step) => (
	request("POST", `/ai/${encodeURIComponent(provider)}/steps/${encodeURIComponent(step)}`)
);

/**
 * Read the checker's faults of a version. Returns {ran, checked, clips, ignored, accepted}, the last three by clip: open
 * faults, those the user ignores, and those the checker config allows. A fault is {id, check, what, text, unit, parts, frame,
 * frames, value?, limit?, range, series?, floor?, path?, fix}; `range` is [lowest, highest] or null, `series` the value over
 * the clip, and `fix` says whether the app may know a change that removes it.
 */
export const getFaults = (modelId, version) => request("GET", `${versionPath(modelId, version)}/faults`);

/** Ignore a fault of a clip, for the model as a whole. Returns the version's faults. */
export const ignoreFault = (modelId, version, clip, fault) => (
	request("POST", `${versionPath(modelId, version)}/faults/ignore`, {clip, fault})
);

/** List an ignored fault with the others again. Returns the version's faults. */
export const unignoreFault = (modelId, version, clip, fault) => (
	request("POST", `${versionPath(modelId, version)}/faults/unignore`, {clip, fault})
);

/**
 * Work out a change that removes a fault and try it out. Returns {job}, whose result is {edit, lines, checked, reason}: the
 * rest of what sendEdit takes and the change in words, or null and why there is none.
 */
export const planFix = (modelId, version, clip, fault) => (
	request("POST", `${versionPath(modelId, version)}/faults/fix`, {clip, fault})
);

/** Read every note of a model, whatever its version. */
export const listNotes = (modelId) => request("GET", `${modelPath(modelId)}/notes`);

/** Add a note. `fields` is {clip, version, frame_start, frame_end, text}. */
export const addNote = (modelId, fields) => request("POST", `${modelPath(modelId)}/notes`, fields);

/** Change some fields of a note and return the whole note. */
export const updateNote = (modelId, noteId, fields) => (
	request("PATCH", `${modelPath(modelId)}/notes/${encodeURIComponent(noteId)}`, fields)
);

/** Delete a note for good. */
export const deleteNote = (modelId, noteId) => (
	request("DELETE", `${modelPath(modelId)}/notes/${encodeURIComponent(noteId)}`)
);

/**
 * Hand a note to the AI. Returns {job}. `acceptLosses` says that what the Blender file lacks may be lost, which only
 * matters for a note about the model itself.
 */
export const sendNote = (modelId, noteId, acceptLosses) => {
	const body = acceptLosses ? {accept_losses: true} : {};
	return request("POST", `${modelPath(modelId)}/notes/${encodeURIComponent(noteId)}/send`, body);
};

/**
 * Apply an edit made by hand. `fields` is {version, clip, kind: "retime", anchors} or
 * {version, clip, kind: "pose", changes, span}, or {version, clip, kind: "events", events} as planFix gives it. Returns {job}.
 */
export const sendEdit = (modelId, fields) => request("POST", `${modelPath(modelId)}/edits`, fields);

/** Read the result that waits for a decision, or null when there is none. */
export const getPending = (modelId) => request("GET", `${modelPath(modelId)}/pending`);

/** Make the waiting result the model's current version. */
export const acceptPending = (modelId) => request("POST", `${modelPath(modelId)}/pending/accept`);

/** Discard the waiting result. `fields` is {reply?}, a line that is added to the note. */
export const rejectPending = (modelId, fields) => request("POST", `${modelPath(modelId)}/pending/reject`, fields);

/** Stop a job that is waiting or running. */
export const cancelJob = (jobId) => request("POST", `/jobs/${encodeURIComponent(jobId)}/cancel`);

/** Read which version runs: {started, now, changed, page}, fingerprints of its files. `changed` says they are newer now. */
export const getVersion = () => request("GET", "/version");

/** Restart the app: now, which is refused while a job runs, or with `wait` when that job is done. */
export const restart = (wait) => request("POST", "/restart", wait ? {wait: true} : {});

/** Read what the app needs and whether it is there: {ready, first_run, checks, sample}. */
export const getSetup = () => request("GET", "/setup");

/** Add the sample model, unless it is there already. Returns it. */
export const addSample = () => request("POST", "/setup/sample");

/** Put a shortcut to the app on the Desktop. */
export const makeShortcut = () => request("POST", "/setup/shortcut");

/** Say that the Setup panel was closed. */
export const dismissSetup = () => request("POST", "/setup/dismiss");

/**
 * List a folder for Browse. `choice` is {path, want, ext, inside}. Returns {path, parent, drives,
 * folders, files}.
 */
export const listFolder = (choice) => request("GET", `/browse?${new URLSearchParams(choice)}`);

/** List a model's props. */
export const listProps = (modelId) => request("GET", `${modelPath(modelId)}/props`);

/**
 * Look for a model's props where the app looks by itself and in the folder given for it. Returns {placed, beside, folder, more}:
 * `placed` has {thing, glb, bones, added} for what the events file puts on bones, with null for a file that was not found,
 * `beside` has {name, glb} for what nothing places, `folder` is the folder given, or null, and `more` says that a folder has
 * more files than were looked at.
 */
export const findProps = (modelId) => request("GET", `${modelPath(modelId)}/props/found`);

/** Add a prop. `fields` is {name, glb, bone, matrix?, group?}. */
export const addProp = (modelId, fields) => request("POST", `${modelPath(modelId)}/props`, fields);

/** Make the props the events file places, from {<name>: <GLB path>}, or without that from every file that was found. */
export const addPropsFromEvents = (modelId, files) => (
	request("POST", `${modelPath(modelId)}/props/from_events`, {files})
);

/** Change a prop's {name?, bone?, group?, matrix?}. */
export const changeProp = (modelId, propId, fields) => (
	request("PATCH", `${modelPath(modelId)}/props/${encodeURIComponent(propId)}`, fields)
);

/** Remove a prop. */
export const removeProp = (modelId, propId) => (
	request("DELETE", `${modelPath(modelId)}/props/${encodeURIComponent(propId)}`)
);

/** Measure the balance of some clips of a version, or of all that move the whole body or the legs. Returns {job}. */
export const runBalance = (modelId, version, clips) => (
	request("POST", `${versionPath(modelId, version)}/physics`, clips ? {clips} : {})
);

/** Read the balance of a clip, or {ran: false} when it was not measured. */
export const getBalance = (modelId, version, clip) => (
	request("GET", `${versionPath(modelId, version)}/physics/${encodeURIComponent(clip)}`)
);

/** Measure the meshes, textures and skin of a version. Returns {job}. */
export const runAudit = (modelId, version) => request("POST", `${versionPath(modelId, version)}/audit`);

/** Read the audit of a version, or {ran: false} when there is none. */
export const getAudit = (modelId, version) => request("GET", `${versionPath(modelId, version)}/audit`);

/** Read what sending a version to the game would write and run. */
export const previewSend = (modelId, version) => request("GET", `${modelPath(modelId)}/send/preview?version=${version}`);

/**
 * Send a version to the game. `plan` is the text of the preview that was looked at; when sending would now do anything
 * else, the error has the status 409. Returns {job}.
 */
export const sendToGame = (modelId, version, plan) => request("POST", `${modelPath(modelId)}/send`, {version, plan});

/** Read one job, with its result when it is done. */
export const getJob = (jobId) => request("GET", `/jobs/${encodeURIComponent(jobId)}`);

/** List the background jobs, running ones first. */
export const listJobs = () => request("GET", "/jobs");

/**
 * Address of a version's GLB, for the model loader. `version` is an entry of the model's versions. The file's hash is
 * part of the address, because the number of a rejected version is used again for another file.
 */
export const glbUrl = (modelId, version) => `/api${versionPath(modelId, version.n)}/glb?sha256=${version.sha256}`;
