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

/** Show exactly what sending a version would write and run, and send it only after a click there. */
export async function askToSend(version = state.model.current) {
	const {id} = state.model;
	const plan = await api.previewSend(id, version);
	showQuestion({
		title: `Send version ${plan.version} to the game`,
		text: "These files are written into the game folder. Copies of the ones they replace are kept for a week.",
		lines: describePlan(plan),
		action: "Send",
		tipName: "send_confirm",
		run: async () => {
			const {job} = await api.sendToGame(id, plan.version);
			await followJob(job);
		},
	});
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
