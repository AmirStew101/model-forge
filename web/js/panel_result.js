// The Result tab, there while a result waits: the app's remarks, the AI's report, what was put back and the faults.

import {selectClip} from "./actions.js";
import {openPending} from "./ai_actions.js";
import {el, tip} from "./dom.js";
import {buildMarkdown} from "./markdown.js";
import {buildFault} from "./panel_faults.js";
import {guarded, state, watch} from "./state.js";

/** Build the clips the AI changed outside the note's scope, which the app has put back. */
function buildPutBack(names) {
	const rows = names.map((name) => (
		el("button", {className: "row", textContent: name, dataset: tip("put_back"), onclick: () => selectClip(name)})
	));
	return el("section", {}, el("h2", {textContent: `Put back ${names.length}`}), ...rows);
}

/** Build the faults the checker found on the note's clip in the result. */
function buildFaultList(clip, faults) {
	const found = faults.clips[clip];
	const heading = el("h2", {textContent: `Faults on ${clip}`});
	if (!found || found.length === 0) {
		return el("section", {}, heading, el("p", {className: "dim", textContent: found ? "No faults" : "Not checked yet"}));
	}
	const pick = (frame) => guarded(() => openPending(frame));
	return el("section", {}, heading, ...found.map((fault) => buildFault(fault, pick)));
}

/** Build the Result tab. */
export function buildResult(root) {
	watch(["pending"], () => {
		const {pending} = state;
		root.replaceChildren();
		if (pending === null) {
			return;
		}

		const remarks = pending.remarks.map((textContent) => (
			el("p", {className: "remark", textContent, dataset: tip("remark")})
		));
		root.append(...remarks);
		if (pending.report) {
			root.append(buildMarkdown(pending.report));
		}
		if (pending.put_back.length > 0) {
			root.append(buildPutBack(pending.put_back));
		}
		if (pending.clip !== null) {
			root.append(buildFaultList(pending.clip, pending.faults));
		}
	});
}
