// The one shared state of the app, the way to change it, and values worked out from it.

import {DEFAULT_PAGE, readPage, savePage} from "./settings.js";
import {mapFrame, unmapFrame} from "./time_map.js";

/** Everything the parts of the page share. Read it freely; change it only through setState. */
export const state = {
	/** Models of the library, as GET /api/models gives them. Null until the first answer. */
	models: null,
	/** The open model, as GET /api/models/{id} gives it, or null. */
	model: null,
	/** Number of the version in view, or null. */
	version: null,
	/** Clips of the version in view, in the API's order. */
	clips: [],
	/** Frames per second of the version in view. */
	fps: 24,
	/** Name of the selected clip, or null. */
	clipName: null,
	/** Position in the clip, in seconds. */
	time: 0,
	playing: false,
	speed: 1,
	loop: true,
	/** Whether another version plays beside the one in view. */
	compare: false,
	/** Number of the version this one is measured against, or null when it is the only one. */
	otherVersion: null,
	/** Clips of the other version while comparing, otherwise empty. */
	otherClips: [],
	/** Answer of the compare endpoint for version against otherVersion, or null while it is unknown. */
	comparison: null,
	/** Answer of the faults endpoint, or null while it is unknown. */
	faults: null,
	/** Every note of the model. */
	notes: [],
	/** Frame range picked on the timeline as [first, last], or null. */
	range: null,
	/** Whether beats can be dragged on the timeline. Ask isRetiming, which also knows when they cannot. */
	retiming: false,
	/**
	 * New timing of a clip that is not applied yet, or null: {key, points, dragged}. `key` names the clip it is for,
	 * `points` is its time map and `dragged` holds the old frames that were moved by hand. Read it with activeRetime.
	 */
	retime: null,
	/** Names of the selected parts, as the GLB has them, in the order they were selected. */
	parts: [],
	/** Whether the selection means the whole clip rather than the frame showing. A marked range goes before both. */
	wholeClip: false,
	/** Whether the Faults tab shows only faults that name a selected part. */
	faultFilter: false,
	/** Id of the fault that is picked in the clip in view, or null. Read the fault with pickedFault. */
	faultId: null,
	/** Whether the picked fault is drawn on the model. It goes on by itself when one is picked. */
	faultView: false,
	/** The tab open on the left: "clips" or "parts". */
	leftTab: "clips",
	/** Bones by kind of clip, as the events file has them, or null. */
	boneSets: null,
	/** Arms, hands, legs and feet of the version in view as [{title, bones}], found by the bones' names, or null. */
	limbParts: null,
	/** How many limbs the version in view has, as {arms, legs, legs_checked, knees_checked}, or null while it is unknown. */
	limbs: null,
	/** Names in the version's events file that match no clip, or null. */
	eventsUnmatched: null,
	/**
	 * What the model in view is made of, or null until it is loaded: {bones, keyed, scale, mirrored}. `bones` lists
	 * {name, parent} from the root down, `keyed` has the bones each clip moves by clip name, `scale` is the meters in one
	 * unit, and `mirrored` whether the bones are turned inside out.
	 */
	rig: null,
	/** Name of the mesh colored in the view from the Model tab, or null. */
	tintMesh: null,
	/** Whether the balance is drawn on the model and the timeline. */
	balance: false,
	/** Measured balances by version and clip; read them with balanceOf in balance.js. */
	physics: {},
	/** The audit of the version in view, {ran: false} when there is none, or null while it is unknown. */
	audit: null,
	/** How the model's surface looks: without its textures, and as wires only. */
	clay: false,
	wireframe: false,
	/** Whether the handle shows on the selected parts. Ask isPosing, which also knows when it cannot. */
	posing: false,
	/** What the handle does: "turn" or "move". */
	poseMode: "turn",
	/** Frames a new pose fades over at each edge, on one frame and on a section. */
	blends: {frame: 4, range: 3},
	/**
	 * A pose made by hand that is not applied yet, or null: {key, changes, span}. `key` names the clip it is for,
	 * `changes` has {rotation?, translation?} by bone, and `span` the frames. Read it with activePose.
	 */
	pose: null,
	/**
	 * Id of the model an edit by hand is being applied to, from the press on Apply until its result is there or it has
	 * failed, or null. The edit is held for as long.
	 */
	applying: null,
	/** What the app needs on this PC, as GET /api/setup gives it, or null while it is unknown. */
	setup: null,
	/** The model's props, and how each is shown by id, where that is not "auto". */
	props: [],
	propModes: {},
	/**
	 * The prop being placed by hand as {id, from}, or null. `from` is the matrix it had when placing started. Ask isPlacing,
	 * which also knows when it cannot be.
	 */
	placing: null,
	/** What the handle does to it: "move" or "turn". */
	placeMode: "move",
	/** Why the props could not be read, or null. */
	propsProblem: null,
	/**
	 * What there is to do because the app and this page are not the same version, or null: "changed", "waiting",
	 * "restarting", "reload", "lost", or "old" for an app that cannot restart itself. update.js sets it.
	 */
	update: null,
	/** Whether Refresh was asked for and waits for unfinished work. */
	reloadHeld: false,
	/** Old frame of the beat or point the arrow keys move, or null. */
	selected: null,
	camera: "free",
	/** Whether the cameras travel over the floor with the model. */
	follow: false,
	/** Distance of the player cameras from the open model, in meters. */
	playerDistance: DEFAULT_PAGE.playerDistance,
	/** The page's own settings and panel sizes, as DEFAULT_PAGE in settings.js. Change them with setPage. */
	page: readPage(),
	/** The tab open on the right: "result", "notes", "faults", "changes", "info", "balance" or "model". */
	tab: "notes",
	/** The AI or edit result that waits for a decision, as GET /api/models/{id}/pending gives it, or null. */
	pending: null,
	skeleton: false,
	/** Background jobs, running ones first. */
	jobs: [],
	/** The top bar's line as {text, error}, or null. */
	message: null,
};

/** Registered watchers as {keys, run}. */
const watchers = [];

/** Call `run` after any of the named state fields changes. */
export function watch(keys, run) {
	watchers.push({keys, run});
}

/** Write fields into the state and call the watchers of those that really changed. */
export function setState(patch) {
	const changed = Object.keys(patch).filter((key) => !Object.is(state[key], patch[key]));
	if (changed.length === 0) {
		return;
	}

	Object.assign(state, patch);
	for (const watcher of watchers) {
		if (watcher.keys.some((key) => changed.includes(key))) {
			watcher.run();
		}
	}
}

/** Change some of the page's own settings and keep them for the next time. */
export function setPage(patch) {
	const page = {...state.page, ...patch};
	if (Object.keys(patch).some((key) => patch[key] !== state.page[key])) {
		savePage(page);
		setState({page});
	}
}

/** Show an error as the top bar's line. */
export function showError(error) {
	setState({message: {text: error.message, error: true}});
}

/** Run an async action and show its failure in the top bar instead of throwing. Returns undefined on failure. */
export async function guarded(action) {
	try {
		return await action();
	}
	catch (error) {
		console.error(error);
		showError(error);
		return undefined;
	}
}

/** The selected clip in the version in view, or undefined when that version does not have it. */
export function ownClip() {
	return state.clips.find((clip) => clip.name === state.clipName);
}

/** The selected clip in the other version while comparing, or undefined. */
export function otherClip() {
	return state.otherClips.find((clip) => clip.name === state.clipName);
}

/** The clip the timeline and panels describe: this version's, or the other's when only that one has it. */
export function shownClip() {
	return ownClip() ?? otherClip();
}

/** What tells one file of a version from another that took its number: when it was made, and its fingerprint. */
export function versionIdentity(model, number) {
	const entry = model?.versions?.find((version) => version.n === number);
	return entry ? `${entry.created} ${entry.sha256}` : "";
}

/** Name of the selected clip in the version in view, which an unapplied edit belongs to. */
export function clipKey() {
	return `${state.model?.id}/${state.version}/${versionIdentity(state.model, state.version)}/${state.clipName}`;
}

/** The new timing of the selected clip, or null. One made for another clip or version never counts. */
export function activeRetime() {
	return state.retime?.key === clipKey() ? state.retime : null;
}

/** The pose of the selected clip that is not applied yet, or null. */
export function activePose() {
	return state.pose?.key === clipKey() ? state.pose : null;
}

/** Frame of the clock at which a frame of this version's clip plays. They differ only while it is being retimed. */
export function toClockFrame(frame) {
	const retime = activeRetime();
	return retime ? mapFrame(retime.points, frame) : frame;
}

/** Frame of this version's clip that plays at a frame of the clock. It may lie between two frames. */
export function toSourceFrame(frame) {
	const retime = activeRetime();
	return retime ? unmapFrame(retime.points, frame) : frame;
}

/** Last frame of the shared clock: the longer of the two clips while comparing, at least 1. */
export function lastFrame() {
	return Math.max(1, Math.round(toClockFrame(ownClip()?.frames ?? 0)), otherClip()?.frames ?? 0);
}

/** The whole frame the clock is on. */
export function currentFrame() {
	// The small addition keeps a time that was set from a frame from rounding down to the frame before.
	return Math.min(lastFrame(), Math.floor(state.time * state.fps + 0.001));
}

/** Notes written on a clip, by frame; null gives those about the model itself. */
export function clipNotes(clip = state.clipName) {
	const notes = state.notes.filter((note) => note.clip === clip);
	return notes.sort((first, second) => (first.frame_start ?? 0) - (second.frame_start ?? 0));
}

/** The checker's open faults of the selected clip. Empty when it has none or was not checked. */
export function clipFaults() {
	return state.faults?.clips[state.clipName] ?? [];
}

/** The picked fault of the selected clip, be it open, ignored or allowed by the config, or null. */
export function pickedFault() {
	if (state.faultId === null || state.faults === null) {
		return null;
	}
	const {clips, ignored = {}, accepted} = state.faults;
	const faults = [clips, ignored, accepted].flatMap((group) => group[state.clipName] ?? []);
	return faults.find((fault) => fault.id === state.faultId) ?? null;
}

/** Whether a fault is about one of the selected parts. */
export function namesPart(fault) {
	return (fault.parts ?? []).some((name) => state.parts.includes(name));
}

/** Whether a note still asks for something. */
export function isUnfinished(note) {
	return note.status !== "done";
}

/** The note the waiting AI result answers, or undefined. */
export function pendingNote() {
	return state.notes.find((note) => note.id === state.pending?.note);
}

/** Entry of the open model's versions with this number. */
export function versionEntry(number) {
	return state.model.versions.find((version) => version.n === number);
}

/** Number of the version another was made from, or null for the first. */
export function baseOf(version) {
	if (version.base !== undefined) {
		return version.base;
	}
	return version.n > 1 ? version.n - 1 : null;
}

/** Whether a job is still waiting or working. */
export function isActive(job) {
	return job.status === "queued" || job.status === "running";
}

/** The newest AI job of a note, or undefined. */
export function noteJob(note) {
	return state.jobs.find((job) => job.kind === "ai" && job.note === note.id);
}

/** The AI or edit job that is waiting or working on the open model, or undefined. */
export function modelJob() {
	return state.jobs.find((job) => ["ai", "edit"].includes(job.kind) && job.model === state.model?.id && isActive(job));
}

/** Whether an edit by hand is on its way for the open model. */
export function isApplying() {
	return state.applying !== null && state.applying === state.model?.id;
}

/** Whether the open model is held: a job is changing it, or a result waits for a decision. */
export function isHeld() {
	return isApplying() || modelJob() !== undefined || state.pending !== null;
}

/** Clips whose motion differs from the other version. A different number of shape keys alone moves nothing. */
export function movedClips() {
	const changed = state.comparison?.changed ?? [];
	return changed.filter((entry) => !entry.only_shapes).map((entry) => entry.clip);
}

/** How a clip differs from the other version: "changed", "added", or null when it is the same or not known. */
export function clipChange(name) {
	if (state.comparison?.added.includes(name)) {
		return "added";
	}
	if (movedClips().includes(name)) {
		return "changed";
	}
	return null;
}
