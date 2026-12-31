// The numbered clip list on the left, grouped by kind, with a filter.

import {selectClip} from "./actions.js";
import {el, formatSeconds, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {clipMenu} from "./menus.js";
import {clipChange, isUnfinished, state, watch} from "./state.js";

/** Heading of each kind of clip, in the order shown. */
const GROUPS = [
	["full_body", "Full body"],
	["upper_body", "Upper body"],
	["legs", "Legs"],
	["face", "Face"],
	["unknown", "Other"],
];

/** Element that holds the groups. */
let list = null;

/** The filter's text field. */
let filter = null;

/** Names of the clips showing, in list order, for the arrow keys. */
let visibleNames = [];

/** Row element of each showing clip by name. */
let rows = new Map();

/** Group key of a clip. A kind the list does not know goes under Other. */
function groupOf(clip) {
	return GROUPS.some(([kind]) => kind === clip.kind) ? clip.kind : "unknown";
}

/** Whether a clip matches the filter by name or by number. */
function matches(clip, text) {
	return clip.name.toLowerCase().includes(text) || String(clip.index) === text;
}

/** Select the clip `offset` places away in the list as it is shown. */
export function selectNeighbor(offset) {
	if (visibleNames.length === 0) {
		return;
	}
	const index = visibleNames.indexOf(state.clipName);
	if (index === -1) {
		selectClip(visibleNames[0]);
		return;
	}
	selectClip(visibleNames[Math.min(visibleNames.length - 1, Math.max(0, index + offset))]);
}

/** Small marks of a clip: changed or new, open notes and faults. */
function buildMarks(clip) {
	const marks = el("span", {className: "marks"});
	const change = clipChange(clip.name);
	if (change === "added") {
		const lead = `Not in v${state.otherVersion}`;
		marks.append(el("i", {className: "mark mark-changed", textContent: "new", dataset: tip("mark_new", lead)}));
	}
	else if (change === "changed") {
		const lead = `Differs from v${state.otherVersion}`;
		marks.append(el("i", {className: "mark mark-changed", textContent: "●", dataset: tip("mark_changed", lead)}));
	}

	const notes = state.notes.filter((note) => note.clip === clip.name && isUnfinished(note)).length;
	if (notes > 0) {
		marks.append(el("i", {className: "mark mark-note", textContent: notes, dataset: tip("mark_notes")}));
	}

	const faults = state.faults?.clips[clip.name]?.length ?? 0;
	if (faults > 0) {
		marks.append(el("i", {className: "mark mark-fault", textContent: faults, dataset: tip("mark_faults")}));
	}
	return marks;
}

/** Build one clip's row. */
function buildRow(clip) {
	const row = el(
		"div",
		{className: "clip", role: "option", dataset: tip("clip", clip.name)},
		el("span", {className: "number", textContent: clip.index}),
		el("span", {className: "name", textContent: clip.name}),
		buildMarks(clip),
		el("span", {className: "length", textContent: formatSeconds(clip.duration)}),
	);
	row.onclick = () => selectClip(clip.name);
	setMenu(row, () => clipMenu(clip));
	return row;
}

/** Draw the whole list again. */
function drawList() {
	const text = filter.value.trim().toLowerCase();
	const shown = state.clips.filter((clip) => matches(clip, text));
	const groups = [];
	visibleNames = [];
	rows = new Map();
	for (const [kind, title] of GROUPS) {
		const clips = shown.filter((clip) => groupOf(clip) === kind);
		if (clips.length === 0) {
			continue;
		}
		const group = el("div", {role: "group", "aria-label": title}, el("h2", {textContent: `${title} ${clips.length}`}));
		for (const clip of clips) {
			const row = buildRow(clip);
			rows.set(clip.name, row);
			visibleNames.push(clip.name);
			group.append(row);
		}
		groups.push(group);
	}

	// Replacing the rows would jump to the top without this.
	const scroll = list.scrollTop;
	list.replaceChildren(...groups);
	list.scrollTop = scroll;
	drawSelection();
}

/** Mark the selected row and bring it into view. */
function drawSelection() {
	for (const [name, row] of rows) {
		row.setAttribute("aria-selected", String(name === state.clipName));
	}
	rows.get(state.clipName)?.scrollIntoView({block: "nearest"});
}

/** Build the clip list and keep it up to date. */
export function buildClips(root) {
	filter = el("input", {
		type: "search",
		placeholder: "Filter",
		"aria-label": "Filter clips",
		dataset: {clipFilter: "", ...tip("clip_filter")},
	});
	list = el("div", {className: "clip-list", role: "listbox", "aria-label": "Clips"});
	filter.oninput = drawList;
	root.append(filter, list);
	watch(["clips", "notes", "faults", "comparison"], drawList);
	watch(["clipName"], drawSelection);
}
