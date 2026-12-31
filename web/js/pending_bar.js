// The bar under the top bar while a result waits: the note it answers or the edit it holds, Accept and Reject.

import {acceptResult, openPending, rejectResult} from "./ai_actions.js";
import {el, isOff, setOff, setTipLead, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {resultMenu} from "./menus.js";
import {guarded, pendingNote, state, watch} from "./state.js";
import {OFF} from "./tips_text.js";

/** Build the bar and keep it up to date. It is hidden while nothing waits. */
export function buildPendingBar(root) {
	const version = el("b", {dataset: tip("result_version")});
	const note = el("button", {className: "quiet pending-note", dataset: tip("result_open")});
	const accept = el("button", {className: "primary", textContent: "Accept", dataset: tip("accept")});
	const reject = el("button", {textContent: "Reject", dataset: tip("reject")});
	const decision = el("div", {className: "pending-buttons"}, accept, reject);

	const reply = el("input", {
		placeholder: "What is still wrong",
		"aria-label": "What is still wrong",
		dataset: tip("reject_reply"),
	});
	const confirm = el("button", {className: "confirm", textContent: "Reject", dataset: tip("reject_confirm")});
	const cancel = el("button", {type: "button", textContent: "Cancel", dataset: tip("reject_cancel")});
	const form = el("form", {className: "pending-buttons", hidden: true}, reply, confirm, cancel);

	/** Show either the two choices or the line that goes with a rejection. */
	function showForm(shown) {
		form.hidden = !shown;
		decision.hidden = shown;
		if (shown) {
			reply.focus();
		}
	}

	/** Send a decision with every button off, so it cannot be sent twice. */
	async function decide(action) {
		const buttons = [accept, reject, confirm, cancel];
		buttons.forEach((button) => setOff(button, OFF.busy));
		await guarded(action);
		buttons.forEach((button) => setOff(button, null));
	}

	note.onclick = () => guarded(() => openPending());
	accept.onclick = () => decide(acceptResult);
	/** Reject at once, or ask for the line that goes with it. */
	function startReject() {
		// What is still wrong goes to the note, and an edit made by hand has none.
		if (state.pending.note === null) {
			decide(() => rejectResult(""));
		}
		else {
			showForm(true);
		}
	}

	reject.onclick = startReject;
	setMenu(root, () => resultMenu(startReject));
	cancel.onclick = () => showForm(false);
	form.onsubmit = (event) => {
		event.preventDefault();
		if (!isOff(confirm)) {
			decide(() => rejectResult(reply.value.trim()));
		}
	};
	root.append(version, note, decision, form);

	watch(["pending", "notes"], () => {
		root.hidden = state.pending === null;
		if (state.pending) {
			const text = pendingNote()?.text ?? state.pending.edit?.summary ?? "";
			version.textContent = `Result v${state.pending.version}`;
			note.textContent = text;
			setTipLead(note, text);
		}
	});
	watch(["pending"], () => {
		reply.value = "";
		showForm(false);
	});
}
