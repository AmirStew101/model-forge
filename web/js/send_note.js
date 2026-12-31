// Sending a note to the AI. A note about the whole model needs a look at its Blender file first, because the AI works
// from that file and the GLB may hold more.

import {sendToAi} from "./ai_actions.js";
import {runAudit} from "./audit.js";
import {showQuestion} from "./dialogs.js";
import {state} from "./state.js";

/** Send a note, asking first when something would be lost. */
export async function sendNote(note) {
	const behind = state.model.blend_behind;
	if (note.clip !== null || behind === undefined || behind?.length === 0) {
		await sendToAi(note);
		return;
	}
	if (behind === null) {
		showQuestion({
			title: "Measure the model first",
			text: "The AI changes the model in its Blender file. Nobody has compared that file with the GLB yet, so something "
				+ "could get lost without a word. The audit compares them. Send the note again when it is done.",
			action: "Audit",
			tipName: "audit",
			run: runAudit,
		});
		return;
	}
	showQuestion({
		title: "The Blender file lacks something",
		text: "The AI works from the Blender file, and the result is made from it. These things are in the GLB but not in the "
			+ "Blender file, so the result will not have them:",
		lines: behind,
		action: "Send anyway",
		tipName: "send_with_losses",
		run: () => sendToAi(note, true),
	});
}
