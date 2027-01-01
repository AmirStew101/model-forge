// The control for a file or a folder: its path, whether it is there, and a button that opens Browse.

import {browse} from "./browse.js";
import {setAllOff} from "./controls.js";
import {el, fillField, setOff, setTipLead, tip} from "./dom.js";
import {OFF, TIPS} from "./tips_text.js";

/** Take the spaces and quotes from around a path, as Windows copies it. */
export function cleanPath(text) {
	return text.trim().replace(/^"(.*)"$/, "$1");
}

/** The last part of a path. */
export const fileName = (path) => path.split(/[\\/]/).at(-1);

/** The folder a path is in. */
export const folderOf = (path) => path.replace(/[\\/][^\\/]*$/, "");

/**
 * Build a file row, which is a control as controls.js describes them. Its answer is a path, or "" for none.
 *
 * `want` is "file" or "folder", `ext` lists the endings a file may have, `title` heads Browse, and `inside()` gives the
 * folder it may not leave. `newName()` is there when the file need not exist yet and gives a name for it. `empty` names
 * the description of the button that empties the row, "path_default" or "path_clear"; without it there is none.
 * `isFound(path)` says whether something is at a path: true, false, or undefined when nobody knows, and `missing` is the
 * description of the mark for when nothing is. `placeholder` says what an empty row means.
 * `near()` gives the folder Browse begins in while the row is empty; without it that is where something was chosen last.
 * `isUsual()` says whether emptying it would change nothing; without it that is so while the row is empty.
 */
export function buildFileRow({
	want = "file", ext = [], title, inside = () => null, newName = null, empty = null, isFound = () => undefined, name = "",
	missing = "path_missing", placeholder = "None", isUsual = null,
	near = () => "",
}) {
	const input = el("input", {name, autocomplete: "off", spellcheck: false, placeholder});
	const mark = el("span", {className: "found"});
	const open = el("button", {type: "button", textContent: "Browse…", dataset: tip("path_browse")});
	const clear = empty && el("button", {type: "button", textContent: TIPS[empty].name, dataset: tip(empty)});
	const root = el("span", {className: "file-row"}, el("span", {className: "path"}, input, mark), open, clear);
	let onChange = () => {};
	/** Why the whole row is off, or null. */
	let offReason = null;

	/** Say whether the file is there. */
	function drawMark(found) {
		mark.hidden = typeof found !== "boolean";
		mark.className = found ? "found" : `found ${missing}`;
		mark.textContent = found ? "✓" : TIPS[missing].name;
		mark.dataset.tip = found ? "path_found" : missing;
	}

	/** Bring the button that empties the row up to date. */
	function drawClear() {
		if (clear) {
			setOff(clear, offReason ?? ((isUsual ? isUsual() : !input.value) ? OFF.path_empty : null));
		}
	}

	/** Show the end of a long path, which tells files apart, and the whole of it in the description. */
	function drawPath() {
		setTipLead(input, input.value);
		drawClear();
		input.scrollLeft = input.scrollWidth;
	}

	/** The folder to begin in for the path the row has. */
	const placeOf = (path) => (want === "folder" ? path : folderOf(path));

	/** Show a path. */
	function write(path) {
		fillField(input, path);
		drawMark(isFound(input.value));
		drawPath();
	}

	input.dataset.tip = "path_text";
	input.onblur = drawPath;
	input.onchange = () => {
		drawMark(undefined);
		onChange();
	};
	open.onclick = async () => {
		const path = cleanPath(input.value);
		const chosen = await browse({
			title,
			want,
			ext,
			inside: inside(),
			start: path ? placeOf(path) : near(),
			fileName: newName && (path ? fileName(path) : newName()),
		});
		open.focus({focusVisible: false});
		if (chosen !== null && chosen !== path) {
			input.value = chosen;
			drawMark(newName ? undefined : true);
			drawPath();
			onChange();
		}
	};
	if (clear) {
		clear.onclick = () => {
			input.value = "";
			drawMark(undefined);
			drawPath();
			onChange();
		};
	}
	// The end of a path can only be shown once the row is on the page.
	new ResizeObserver(drawPath).observe(input);
	return {
		root,
		read: () => cleanPath(input.value),
		write,
		listen: (changed) => {
			onChange = changed;
		},
		/** Say something else about an empty row. */
		setPlaceholder: (text) => {
			input.placeholder = text;
		},
		setOff: (reason) => {
			offReason = reason;
			setAllOff([input, open], reason);
			drawClear();
		},
	};
}
