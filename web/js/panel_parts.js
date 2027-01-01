// The Parts tab on the left: the model's bones in groups, to pick what is meant to be edited.

import {el, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {partMenu} from "./menus.js";
import {addParts, partGroups, selectParts, togglePart} from "./parts.js";
import {state, watch} from "./state.js";

/** Indent of each step down the skeleton, in pixels. */
const INDENT = 10;

/** Build the Parts tab. */
export function buildParts(root) {
	const filter = el("input", {
		type: "search",
		placeholder: "Filter",
		"aria-label": "Filter parts",
		dataset: tip("part_filter"),
	});
	const list = el("div", {className: "part-list", role: "listbox", "aria-label": "Parts", "aria-multiselectable": "true"});

	/** Names of the parts showing, in list order, and the row of each. */
	let shown = [];
	const rows = new Map();

	/** The part a run with Shift starts from. */
	let anchor = null;

	/** Select by a click: alone, added or taken out with Ctrl, or as a run from the last one with Shift. */
	function pick(name, event) {
		if (event.shiftKey && shown.includes(anchor)) {
			const [first, last] = [shown.indexOf(anchor), shown.indexOf(name)].sort((one, two) => one - two);
			const run = shown.slice(first, last + 1);
			if (event.ctrlKey) {
				addParts(run);
			}
			else {
				selectParts(run);
			}
			return;
		}
		anchor = name;
		if (event.ctrlKey) {
			togglePart(name);
		}
		else {
			selectParts([name]);
		}
	}

	/** Build a group's heading, which selects all of it. */
	function buildHeading(title, names) {
		const textContent = `${title} ${names.length}`;
		const heading = el("button", {className: "part-group", textContent, dataset: tip("part_group")});
		heading.onclick = (event) => (event.ctrlKey ? addParts(names) : selectParts(names));
		return heading;
	}

	/** Draw the list again. */
	function drawList() {
		const text = filter.value.trim().toLowerCase();
		shown = [];
		rows.clear();
		list.replaceChildren();
		for (const {title, bones} of partGroups()) {
			const found = bones.filter(({name}) => name.toLowerCase().includes(text));
			if (found.length === 0) {
				continue;
			}
			list.append(buildHeading(title, found.map(({name}) => name)));
			for (const {name, depth} of found) {
				const style = {paddingLeft: `${12 + depth * INDENT}px`};
				const row = el("div", {className: "part", role: "option", textContent: name, style, dataset: tip("part", name)});
				row.onclick = (event) => pick(name, event);
				setMenu(row, () => partMenu(name));
				rows.set(name, row);
				shown.push(name);
				list.append(row);
			}
		}
		drawSelection();
	}

	/** Mark the selected rows. */
	function drawSelection() {
		const chosen = new Set(state.parts);
		rows.forEach((row, name) => row.setAttribute("aria-selected", String(chosen.has(name))));
		rows.get(state.parts.at(-1))?.scrollIntoView({block: "nearest"});
	}

	filter.oninput = drawList;
	root.append(filter, list);
	watch(["rig", "boneSets", "limbParts"], drawList);
	watch(["parts"], drawSelection);
}
