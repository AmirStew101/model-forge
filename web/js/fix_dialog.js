// The window behind “Fix…”: it works out a change that removes a fault, says what it is, and makes it on Apply.

import * as api from "./api.js";
import {closeDialog, openDialog} from "./dialogs.js";
import {el, setOff, tip} from "./dom.js";
import {waitForJob} from "./jobs.js";
import {guarded, setState, state, watch} from "./state.js";
import {OFF} from "./tips_text.js";

/** The line that says how far the working out is, and the id of its job; null while nothing is worked out. */
let working = null;

/** Keep the open window's line in step with its job. */
export function followFix() {
	watch(["jobs"], () => {
		const job = state.jobs.find((entry) => entry.id === working?.job);
		if (job) {
			working.line.textContent = job.status === "queued" ? "Waiting for other work to end" : job.step ?? "Starting";
		}
	});
}

/** Make the change as an edit by hand. The model is held until the result is there, as for any other. */
async function applyFix(modelId, fields) {
	closeDialog();
	setState({message: null, applying: modelId});
	await guarded(async () => {
		const {job} = await api.sendEdit(modelId, fields);
		await waitForJob(job);
	});
	setState({applying: null});
}

/** Open the window for a fault of the clip in view and work the change out. Nothing is changed before Apply. */
export async function showFix(fault) {
	const {id} = state.model;
	const {version, clipName: clip} = state;
	const line = el("p", {className: "dim", role: "status", textContent: "Starting"});
	const answer = el("div", {className: "fix-answer"}, line);
	const cancel = el("button", {textContent: "Cancel", dataset: tip("fix_cancel")});
	const apply = el("button", {className: "primary", textContent: "Apply", dataset: tip("fix_apply")});
	const content = el(
		"div",
		{className: "question fix"},
		el("h2", {textContent: `Fix on ${clip}`}),
		el("p", {className: "dim", textContent: fault.text}),
		answer,
		el("div", {className: "form-buttons"}, cancel, apply),
	);
	let job = null;
	/** Cancel the job that has not answered: nobody will see what it finds, and it keeps other work waiting. */
	const drop = () => {
		if (job !== null) {
			// It may have just ended by itself.
			api.cancelJob(job).catch(() => {});
		}
	};
	setOff(apply, OFF.fix_working);
	cancel.onclick = closeDialog;
	openDialog(content, id, drop);

	try {
		({job} = await api.planFix(id, version, clip, fault.id));
		// The window may have gone before there was an id to cancel the job by.
		if (!content.isConnected) {
			drop();
			return;
		}
		working = {line, job};
		const ended = await waitForJob(job);
		const {result, error} = await api.getJob(job);
		job = null;
		if (!content.isConnected) {
			return;
		}
		if (ended.status !== "done") {
			throw new Error(error ?? "It could not be worked out.");
		}
		if (result.edit === null) {
			answer.replaceChildren(el("b", {textContent: "No change is sure to help here"}), el("p", {textContent: result.reason}));
			cancel.textContent = "Close";
			apply.hidden = true;
			return;
		}
		answer.replaceChildren(
			el("b", {textContent: "What would change"}),
			...result.lines.map((textContent) => el("p", {textContent})),
			el("p", {className: "dim", textContent: result.checked}),
		);
		setOff(apply, null);
		apply.onclick = () => applyFix(id, {version, clip, ...result.edit});
	}
	catch (failure) {
		job = null;
		line.className = "form-error";
		line.textContent = failure.message;
		setOff(apply, OFF.fix_failed);
	}
	finally {
		if (working?.line === line) {
			working = null;
		}
	}
}
