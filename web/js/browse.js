// Browse: a small window over the others in which a file or a folder is chosen.

import {listFolder} from "./api.js";
import {el, formatDate, isOff, setOff, tip} from "./dom.js";
import {OFF} from "./tips_text.js";

/** The folder something was chosen in last, where the next choice without a place of its own begins. */
let lastFolder = "";

/** What leaves the open window without a choice, or null while none is open. */
let leave = null;

/** Close the window, if it is open, as Cancel does. */
export function cancelBrowse() {
	leave?.();
}

/** Put the folders whose names begin with a dot, which programs keep for themselves, after the others. */
function sortFolders(names) {
	const isOwn = (name) => name.startsWith(".");
	return [...names.filter((name) => !isOwn(name)), ...names.filter(isOwn)];
}

/** Write a file's size. */
function formatSize(bytes) {
	return bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.ceil(bytes / 1e3)} KB`;
}

/** Put a name behind a folder. */
const join = (folder, name) => `${folder.replace(/[\\/]$/, "")}\\${name}`;

/** Split a folder's path into its steps as [name, path], without those above `inside`. */
function stepsOf(path, inside) {
	const steps = [];
	for (const name of path.split(/[\\/]/).filter(Boolean)) {
		steps.push([name, steps.length === 0 ? `${name}\\` : join(steps.at(-1)[1], name)]);
	}
	const top = inside ? inside.split(/[\\/]/).filter(Boolean).length - 1 : 0;
	return steps.slice(Math.max(0, top));
}

/**
 * Let the user choose a file or a folder. `want` is "file" or "folder", `ext` the endings a file may have, `inside` a
 * folder that cannot be left, `start` the folder to begin in, and `fileName` a name to begin with when the file need not
 * exist yet. Returns the path, or null when it was left without one.
 */
export function browse({title, want, ext = [], inside = null, start = "", fileName = null}) {
	const isNew = fileName !== null;
	const drives = el("select", {"aria-label": "Drive", dataset: tip("browse_drive")});
	const up = el("button", {type: "button", textContent: "Up", dataset: tip("browse_up")});
	const steps = el("nav", {className: "steps", "aria-label": "Folder"});
	const list = el("div", {className: "browse-list", role: "listbox", "aria-label": title});
	const error = el("p", {className: "form-error", role: "alert"});
	const boxTip = isNew ? "browse_name" : "browse_path";
	const box = el("input", {autocomplete: "off", spellcheck: false, value: fileName ?? "", dataset: tip(boxTip)});
	const label = isNew ? "File name" : "Path";
	const cancel = el("button", {type: "button", textContent: "Cancel", dataset: tip("form_cancel")});
	const choose = el("button", {
		type: "button",
		className: "primary",
		textContent: want === "folder" ? "Choose this folder" : "Choose",
		dataset: tip("browse_choose"),
	});
	const content = el(
		"div",
		{className: "window browse", role: "dialog", "aria-modal": "true", "aria-label": title},
		el("header", {}, el("h2", {textContent: title})),
		el("div", {className: "browse-bar"}, drives, up, steps),
		list,
		error,
		el("label", {className: "browse-path"}, el("span", {textContent: label}), box),
		el("div", {className: "form-buttons"}, cancel, choose),
	);
	const layer = el("section", {className: "browse-layer"}, content);
	const below = document.getElementById("dialog");

	return new Promise((resolve) => {
		/** The folder showing, as the server gave it, or null. */
		let place = null;

		/** Close the window with an answer. */
		function finish(answer) {
			if (answer !== null && place) {
				lastFolder = place.path;
			}
			document.removeEventListener("keydown", onKey, true);
			leave = null;
			below.inert = false;
			layer.remove();
			resolve(answer);
		}

		/** Keep Escape from closing the window underneath. */
		function onKey(event) {
			if (event.key === "Escape") {
				event.preventDefault();
				event.stopPropagation();
				finish(null);
			}
		}

		/** Bring the button up to date with what the box holds. */
		function drawChoice() {
			const missing = want === "folder" ? OFF.no_folder : OFF.no_file;
			setOff(choose, box.value.trim() ? null : missing);
		}

		/** Mark one line of the list and put it in the box. */
		function pick(row, name) {
			list.querySelectorAll("[aria-selected='true']").forEach((other) => other.setAttribute("aria-selected", "false"));
			row.setAttribute("aria-selected", "true");
			box.value = isNew ? name : join(place.path, name);
			drawChoice();
		}

		/** Build the line of a folder. */
		function buildFolder(name) {
			const look = {type: "button", role: "option", className: "entry folder", dataset: tip("browse_folder")};
			const row = el("button", look, name);
			row.onclick = () => {
				if (want === "folder") {
					pick(row, name);
				}
			};
			row.ondblclick = () => load(join(place.path, name));
			row.onkeydown = (event) => {
				if (event.key === "Enter") {
					event.preventDefault();
					load(join(place.path, name));
				}
			};
			return row;
		}

		/** Build the line of a file. */
		function buildFile({name, bytes, modified}) {
			const facts = [formatSize(bytes), formatDate(modified)].map((text) => el("span", {className: "dim", textContent: text}));
			const row = el(
				"button",
				{type: "button", role: "option", className: "entry file", dataset: tip("browse_file")},
				el("span", {textContent: name}),
				...facts,
			);
			row.onclick = () => pick(row, name);
			row.ondblclick = () => finish(join(place.path, name));
			return row;
		}

		/** Show a folder. Returns whether that worked; the reason shows when it did not. */
		async function load(path) {
			error.textContent = "";
			let found;
			try {
				found = await listFolder({path, want, ext: ext.join(","), inside: inside ?? ""});
			}
			catch (failure) {
				error.textContent = failure.message;
				return false;
			}
			place = found;
			drives.replaceChildren(...found.drives.map((drive) => el("option", {value: drive, textContent: drive})));
			drives.value = found.drives.find((drive) => found.path.toLowerCase().startsWith(drive.toLowerCase())) ?? "";
			drives.hidden = inside !== null;
			setOff(up, found.parent ? null : OFF.no_parent);
			steps.replaceChildren(...stepsOf(found.path, inside).map(([name, target]) => {
				const step = el("button", {type: "button", className: "quiet", textContent: name, dataset: tip("browse_step")});
				step.onclick = () => load(target);
				return step;
			}));
			steps.scrollLeft = steps.scrollWidth;
			list.replaceChildren(...sortFolders(found.folders).map(buildFolder), ...found.files.map(buildFile));
			if (list.childElementCount === 0) {
				const nothing = want === "folder" ? "No folders in here" : `No folders or ${ext.join(", ")} files in here`;
				list.append(el("p", {className: "empty", textContent: nothing}));
			}
			list.scrollTop = 0;
			if (!isNew) {
				box.value = want === "folder" ? found.path : "";
			}
			drawChoice();
			return true;
		}

		/** Whether a text is the path of a file of the right kind. */
		const isFile = (text) => want === "file" && ext.some((ending) => text.toLowerCase().endsWith(ending));

		/** Answer with what the box holds, or go there when it names a folder. */
		function answer() {
			const text = box.value.trim().replace(/^"(.*)"$/, "$1");
			if (isNew) {
				finish(join(place.path, isFile(text) ? text : `${text}${ext[0]}`));
			}
			else if (want === "folder" || isFile(text)) {
				finish(text);
			}
			else {
				load(text);
			}
		}

		leave = () => finish(null);
		cancel.onclick = leave;
		choose.onclick = answer;
		up.onclick = () => load(place.parent);
		drives.onchange = () => load(drives.value);
		box.oninput = drawChoice;
		box.onkeydown = (event) => {
			if (event.key !== "Enter") {
				return;
			}
			event.preventDefault();
			if (want === "folder") {
				load(box.value.trim());
			}
			else if (!isOff(choose)) {
				answer();
			}
		};
		document.addEventListener("keydown", onKey, true);
		below.inert = true;
		document.body.append(layer);
		drawChoice();
		// The old place may be gone, and then the server's own starting place is as good as any.
		const first = start || (inside ? "" : lastFolder);
		load(first).then(async (worked) => {
			if (!worked && first) {
				await load(inside ?? "");
			}
			box.focus({focusVisible: false});
		});
	});
}
