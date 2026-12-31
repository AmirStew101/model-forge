// Windows over the page: the frame they all share, and the forms that add a model, add a version or rename one.

import {addModel, addVersion, labelVersion} from "./actions.js";
import {el, setOff, tip} from "./dom.js";
import {buildFileRow, cleanPath, fileName} from "./file_row.js";
import {OFF} from "./tips_text.js";

/**
 * Fields of a new model: the API's name, the label, its description and whether it must be filled in. One with `ext` is a
 * file with one of these endings.
 */
const MODEL_FIELDS = [
	{name: "glb", label: "Model file", tip: "form_source", required: true, ext: [".glb", ".fbx", ".obj", ".blend"]},
	{name: "name", label: "Name", tip: "form_name", required: true},
	{name: "blend", label: "Blender file", tip: "form_blend", ext: [".blend"]},
	{name: "events", label: "Events file", tip: "form_events", ext: [".json"]},
	{name: "checker_config", label: "Checker config", tip: "form_checker", ext: [".json"]},
];

/** Fields of a version added from a file. */
const VERSION_FIELDS = [
	{name: "glb", label: "GLB", tip: "form_version_glb", required: true, ext: [".glb"]},
	{name: "events", label: "Events file", tip: "form_events", ext: [".json"]},
	{name: "label", label: "Label", tip: "form_label"},
];

/** The section that holds the open window. */
const section = document.getElementById("dialog");

/** Parts of the page that cannot be used while a window is over them. */
const behind = ["topbar", "update", "pending", "workspace"].map((id) => document.getElementById(id));

/** Whether a window is open. */
export function isDialogOpen() {
	return !section.hidden;
}

/** Show a window. */
export function openDialog(content) {
	section.replaceChildren(content);
	section.hidden = false;
	behind.forEach((element) => {
		element.inert = true;
	});
}

/** Close the open window. */
export function closeDialog() {
	section.hidden = true;
	section.replaceChildren();
	behind.forEach((element) => {
		element.inert = false;
	});
}

/** Build the head of a large window: its title and a button that closes it. */
export function buildDialogHead(title) {
	const close = el("button", {
		className: "quiet",
		textContent: "×",
		"aria-label": "Close",
		dataset: tip("dialog_close"),
	});
	close.onclick = closeDialog;
	return el("header", {}, el("h2", {textContent: title}), close);
}

/**
 * Show a question: a title, a text, a list of lines, and a button that does it. `run` may throw, which keeps the window
 * open with the reason. Without an action there is only the way out.
 */
export function showQuestion({title, text, lines = [], action, tipName, run}) {
	const error = el("p", {className: "form-error", role: "alert"});
	const leave = {textContent: action ? "Cancel" : "Close", dataset: tip(action ? "form_cancel" : "dialog_close")};
	const cancel = el("button", leave);
	const buttons = el("div", {className: "form-buttons"}, cancel);
	cancel.onclick = closeDialog;
	if (action) {
		const go = el("button", {className: "primary", textContent: action, dataset: tip(tipName)});
		go.onclick = async () => {
			setOff(go, OFF.busy);
			try {
				await run();
				closeDialog();
			}
			catch (failure) {
				error.textContent = failure.message;
				setOff(go, null);
			}
		};
		buttons.append(go);
	}
	const list = el("ul", {className: "question-lines"}, ...lines.map((line) => el("li", {textContent: line})));
	const content = el("div", {className: "question"}, el("h2", {textContent: title}), el("p", {textContent: text}), list);
	content.append(error, buttons);
	openDialog(content);
	buttons.lastElementChild.focus({focusVisible: false});
}

/** Show the form for a new model. Cancel does `back`, which can open the window it was opened from. */
export function showAddModel(back = closeDialog) {
	showForm({title: "Add model", action: "Add", fields: MODEL_FIELDS, submit: addModel, back});
}

/** Show the form for a version from any file. */
export function showAddVersion() {
	showForm({title: "Add version", action: "Add", fields: VERSION_FIELDS, submit: addVersion});
}

/** Show the form that changes the label of a version. */
export function showRenameVersion(version) {
	const fields = VERSION_FIELDS.filter((field) => field.name === "label");
	const submit = ({label}) => labelVersion(version, label ?? "");
	showForm({title: `Label of v${version.n}`, action: "Save", fields, values: version, submit});
}

/** Read the filled-in fields. Quotes around a path, as Windows copies it, are taken off. */
function readFields(form) {
	const fields = {};
	for (const [name, value] of new FormData(form)) {
		const text = cleanPath(value);
		if (text) {
			fields[name] = text;
		}
	}
	return fields;
}

/** Build one labeled field: a file row, or a text box. `onFile` gets the path when a file was chosen. */
function buildField(field, value, onFile) {
	const optional = field.required ? null : el("small", {textContent: "optional"});
	const label = el("span", {}, field.label, optional);
	if (field.ext) {
		const placeholder = field.required ? "Choose a file" : "None";
		const row = buildFileRow({name: field.name, ext: field.ext, title: `Choose the ${field.label}`, placeholder});
		row.write(value);
		row.listen(() => onFile(field, row.read()));
		const input = row.root.querySelector("input");
		input.required = field.required ?? false;
		input.setAttribute("aria-label", field.label);
		return el("div", {className: "field", dataset: tip(field.tip)}, label, row.root);
	}
	const input = el("input", {
		name: field.name,
		value,
		required: field.required ?? false,
		autocomplete: "off",
		spellcheck: false,
	});
	return el("label", {className: "field", dataset: tip(field.tip)}, label, input);
}

/**
 * Show a form. `submit` gets the filled-in fields by name, and a function that shows a line while it works. It may
 * throw, which keeps the form open with the reason.
 * `back` is what Cancel does.
 */
export function showForm({title, action, fields, values = {}, submit, back = closeDialog}) {
	const rows = fields.map((field) => buildField(field, values[field.name] ?? "", suggestName));
	const error = el("p", {className: "form-error", role: "alert"});
	const working = el("p", {className: "dim", role: "status"});
	const cancel = el("button", {type: "button", textContent: "Cancel", dataset: tip("form_cancel")});
	const dataset = tip(action === "Add" ? "form_add" : "form_save");
	const send = el("button", {className: "primary", textContent: action, dataset});
	const buttons = el("div", {className: "form-buttons"}, cancel, send);
	const form = el("form", {}, el("h2", {textContent: title}), ...rows, error, working, buttons);

	/** Name the model after its file while it has no name, such as "Forest guard" for forest_guard.glb. */
	function suggestName(field, path) {
		const input = form.elements.namedItem("name");
		if (field.name === "glb" && input && !input.value.trim()) {
			const words = fileName(path).replace(/\.[^.]*$/, "").replace(/[_-]+/g, " ").trim();
			input.value = words.charAt(0).toUpperCase() + words.slice(1);
		}
	}

	/** Whether the answer is still being sent. */
	let sending = false;

	cancel.onclick = () => back();
	form.onsubmit = async (event) => {
		event.preventDefault();
		if (sending) {
			return;
		}
		sending = true;
		setOff(send, OFF.busy);
		error.textContent = "";
		try {
			await submit(readFields(form), (text) => {
				working.textContent = text;
			});
			closeDialog();
		}
		catch (failure) {
			// Shown here because the form covers the page and the cause is in one of its fields.
			error.textContent = failure.message;
		}
		sending = false;
		working.textContent = "";
		setOff(send, null);
	};
	openDialog(form);
	form.querySelector("input").focus();
}
