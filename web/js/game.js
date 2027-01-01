// Sending a version to the game: showing what would be written, sending it after a yes, and saying how it went.

import * as api from "./api.js";
import {isDialogOpen, showQuestion} from "./dialogs.js";
import {formatDate} from "./dom.js";
import {followJob} from "./jobs.js";
import {setState, state} from "./state.js";

/** Write a size in megabytes, or in kilobytes when it is small. */
function formatBytes(bytes) {
	return bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.ceil(bytes / 1e3)} KB`;
}

/** Say what happens to one file. */
function describeFile(file) {
	const size = formatBytes(file.bytes);
	if (!file.exists) {
		return `New: ${file.to} (${size})`;
	}
	return `Overwritten: ${file.to} (${formatBytes(file.bytes_now)} from ${formatDate(file.modified)}, becomes ${size})`;
}

/** Say what a send would write and run, line by line, from the server's preview. */
export function describePlan(plan) {
	const command = plan.then_run ? `Then this command runs in ${plan.run_in}: ${plan.then_run}` : "No command runs afterwards.";
	return [...plan.files.map(describeFile), command];
}

/** The lines that say why the version's events stay behind: they are the game's own calls, or nobody said where they go. */
const CALLS_STAY = "The events are not sent: moments you moved with Retime have to be moved in the game’s own file.";
const NO_PLACE = "The events file is not sent, because it has no place in the game yet. Set “Events file goes to” in Settings, on the "
	+ "“Send to game” tab.";

/** The line about events that stay behind, as showQuestion takes it, or null when they are sent or there are none. */
function eventsRemark(plan) {
	if (!plan.events_not_sent) {
		return null;
	}
	return plan.events_from_calls ? {text: CALLS_STAY, tipName: "send_no_events"} : {text: NO_PLACE, tipName: "game_events_to"};
}

/** Show exactly what sending a version would write and run, and send it only after a click there. */
export async function askToSend(version = state.model.current) {
	const {id} = state.model;
	showPlan(id, await api.previewSend(id, version));
}

/** Show the preview of a send and ask. `lead` is said before it. */
function showPlan(id, plan, lead = "") {
	showQuestion({
		modelId: id,
		title: `Send version ${plan.version} to the game`,
		text: `${lead}These files are written into the game folder. Copies of the ones they replace are kept for a week.`,
		lines: describePlan(plan),
		remark: eventsRemark(plan),
		action: "Send",
		tipName: "send_confirm",
		run: () => send(id, plan),
	});
}

/** Send what a preview showed. When it is no longer what would be done, what would be done now is shown instead. */
async function send(id, plan) {
	let job;
	try {
		({job} = await api.sendToGame(id, plan.version, plan.plan));
	}
	catch (error) {
		const now = error.status === 409 ? await api.previewSend(id, plan.version) : null;
		if (now === null || now.plan === plan.plan) {
			throw error;
		}
		// The question may have been left meanwhile, and then nobody waits for another.
		if (isDialogOpen()) {
			showPlan(id, now, "This has changed since it was shown, so nothing was sent. It is now as follows. ");
		}
		return;
	}
	await followJob(job);
}

/** Say how sending went: in one line when it worked, and with everything that is known when it did not. */
export function takeSent(job) {
	const files = (job.written ?? []).map((file) => file.to);
	const lines = job.lines ?? [];
	if (job.status === "done") {
		const names = files.map((path) => path.split(/[\\/]/).at(-1)).join(" and ");
		const said = lines.length > 0 ? ` The command said: ${lines.at(-1)}` : "";
		setState({message: {text: `Sent ${names} to the game.${said}`, error: false}});
	}
	else if (job.status === "failed" && files.length + lines.length > 0 && !isDialogOpen()) {
		showQuestion({
			title: "Sending did not finish",
			text: job.error,
			lines: [...files.map((path) => `Written: ${path}`), ...lines.map((line) => `The command said: ${line}`)],
		});
	}
}
