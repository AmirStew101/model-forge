// What the user can do with the AI: send it a note, stop it, and decide on its result.

import {currentPlace, loadModels, openModel, openPlace, pendingPlace} from "./actions.js";
import * as api from "./api.js";
import {followJob, pollJobs} from "./jobs.js";
import {setState, state} from "./state.js";

/** Read the notes again, after the server has changed one. */
async function reloadNotes() {
	const {id} = state.model;
	const notes = await api.listNotes(id);
	if (state.model.id === id) {
		setState({notes});
	}
}

/** Send a note to the AI and follow its job. `acceptLosses` is explained in send_note.js. */
export async function sendToAi(note, acceptLosses = false) {
	const {job} = await api.sendNote(state.model.id, note.id, acceptLosses);
	await followJob(job);
	await reloadNotes();
}

/** Stop an AI or edit job. */
export async function cancelJob(job) {
	await api.cancelJob(job.id);
	await pollJobs();
}

/** Take in an AI or edit job of the open model that has ended: show its result, or only the note's new status. */
export async function takeJob(job) {
	if (job.status === "done") {
		await openModel(state.model.id, {...currentPlace(), result: true});
		// A result is a new version, which the list of models counts.
		await loadModels();
	}
	else {
		await reloadNotes();
	}
}

/** Show the waiting result beside the version it was made from, at `frame` or else where the note was written. */
export async function openPending(frame) {
	const place = pendingPlace(state.notes, state.pending);
	await openPlace({...place, frame: frame ?? place.frame});
}

/** Show the model's current version on the clip in view, after a decision has changed the versions. */
async function openDecided() {
	const {clip, frame} = currentPlace();
	await openModel(state.model.id, {clip, frame});
	await loadModels();
}

/** Make the waiting result the current version. */
export async function acceptResult() {
	await api.acceptPending(state.model.id);
	await openDecided();
}

/** Discard the waiting result. `reply` is what is still wrong, or an empty text. */
export async function rejectResult(reply) {
	await api.rejectPending(state.model.id, reply ? {reply} : {});
	await openDecided();
}
