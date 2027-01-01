// Windows over the page: the frame they all share, and the forms that add a model, add a version or rename one.

import {addModel, addVersion, labelVersion} from "./actions.js";
import {filesBeside} from "./api.js";
import {cancelBrowse} from "./browse.js";
import {el, setOff, tip} from "./dom.js";
import {buildFileRow, cleanPath, fileName, folderOf} from "./file_row.js";
import {showError, state, watch} from "./state.js";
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
	{name: "physics_config", label: "Balance config", tip: "form_physics", ext: [".json"]},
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

/** Id of the model the open window is about, or null for one about the app. */
let owner = null;

/** What the open window has asked to be done when it goes, or null. */
let whenGone = null;

/** Whether a window is open. */
export function isDialogOpen() {
	return !section.hidden;
}

/**
 * Show a window. `modelId` names the model it is about, and with that model it goes. `onGone` is called once it is closed
 * or another window takes its place.
 */
export function openDialog(content, modelId = null, onGone = null) {
	whenGone?.();
	whenGone = onGone;
	owner = modelId;
	section.replaceChildren(content);
	section.hidden = false;
	behind.forEach((element) => {
		// The line that says why the page was not loaded again is shown over the window, and stays usable.
		element.inert = !element.classList.contains("held");
	});
}

/** Close the open window. */
export function closeDialog() {
	whenGone?.();
	whenGone = null;
	cancelBrowse();
	owner = null;
	section.hidden = true;
	section.replaceChildren();
	behind.forEach((element) => {
		element.inert = false;
	});
}

/** Say that the open window is now about a model, or with null about the app, for a window with tabs for either. */
export function setDialogModel(modelId) {
	owner = modelId;
}

/** Close a window about a model when that model is gone, so that nothing in it is written to another one. */
export function closeWithModel() {
	watch(["models"], () => {
		if (owner !== null && !state.models.some((model) => model.id === owner)) {
			closeDialog();
		}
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

/** Say in `line` why something failed, or in the top bar when its window is gone. */
function sayFailure(content, line, failure) {
	if (content.isConnected) {
		line.textContent = failure.message;
	}
	else {
		showError(failure);
	}
}

/**
 * Show a question: a title, a text, a list of lines, and a button that does it. `run` may throw, which keeps the window
 * open with the reason. Without an action there is only the way out. `remark` is {text, tipName}, a line under the list
 * with a description, or null, and `modelId` names the model it is about.
 */
export function showQuestion({title, text, lines = [], remark = null, action, tipName, run, modelId = null}) {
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
				// It may have been closed meanwhile, with another window open now.
				if (content.isConnected) {
					closeDialog();
				}
			}
			catch (failure) {
				sayFailure(content, error, failure);
				setOff(go, null);
			}
		};
		buttons.append(go);
	}
	const list = el("ul", {className: "question-lines"}, ...lines.map((line) => el("li", {textContent: line})));
	const content = el("div", {className: "question"}, el("h2", {textContent: title}), el("p", {textContent: text}), list);
	if (remark) {
		content.append(el("p", {textContent: remark.text, dataset: tip(remark.tipName)}));
	}
	content.append(error, buttons);
	openDialog(content, modelId);
	buttons.lastElementChild.focus({focusVisible: false});
}

/** Show the form for a new model. Cancel does `back`, which can open the window it was opened from. */
export function showAddModel(back = closeDialog) {
	showForm({title: "Add model", action: "Add", fields: MODEL_FIELDS, submit: addModel, back});
}

/** Show the form for a version from any file. */
export function showAddVersion() {
	showForm({title: "Add version", action: "Add", fields: VERSION_FIELDS, submit: addVersion, modelId: state.model.id});
}

/** Show the form that changes the label of a version. */
export function showRenameVersion(version) {
	const fields = VERSION_FIELDS.filter((field) => field.name === "label");
	const submit = ({label}) => labelVersion(version, label ?? "");
	showForm({title: `Label of v${version.n}`, action: "Save", fields, values: version, submit, modelId: state.model.id});
}

/** A name for a model from its file's name, such as "Hero knight" for hero_knight.glb. */
export function nameFromFile(path) {
	const words = fileName(path).replace(/\.[^.]*$/, "").replace(/[_-]+/g, " ").trim();
	return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * What the file fields of a form show for the files found beside the model's own: a path, or "" for none, by field name.
 * `found` is what filesBeside answered. Fields in `byHand`, which the person typed in or cleared, are left out.
 */
export function fillsFromBeside(found, byHand, fields = MODEL_FIELDS) {
	const names = fields.filter((field) => field.ext && !field.required).map((field) => field.name);
	return Object.fromEntries(names.filter((name) => !byHand.has(name)).map((name) => [name, found[name] ?? ""]));
}

/** Read the fields as typed, by name. Quotes around a path are taken off, and empty ones are left out. */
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

/**
 * The folder that Browse begins in for an empty file field: that of the model's own file when it is given in the form, or
 * else that of the model the form is about. Without either it begins where something was chosen last.
 */
function folderNear(files, modelId) {
	const source = files.get("glb")?.read() || (modelId === null ? "" : state.model?.source.glb);
	return source ? folderOf(source) : "";
}

/**
 * Build one labeled field: a file row, which is also put in `files` by the field's name, or a text box. `modelId` names the
 * model the form is about, or is null.
 */
function buildField(field, value, files, modelId) {
	const optional = field.required ? null : el("small", {textContent: "optional"});
	const label = el("span", {}, field.label, optional);
	if (field.ext) {
		const placeholder = field.required ? "Choose a file" : "None";
		const near = () => folderNear(files, modelId);
		const row = buildFileRow({name: field.name, ext: field.ext, title: `Choose the ${field.label}`, placeholder, near});
		row.write(value);
		files.set(field.name, row);
		const input = row.root.querySelector("input");
		input.required = field.required ?? false;
		input.setAttribute("aria-label", field.label);
		return el("div", {className: "field", dataset: tip(field.tip)}, label, row.root);
	}
	const input = el("input", {
		name: field.name,
		defaultValue: value,
		required: field.required ?? false,
		autocomplete: "off",
		spellcheck: false,
	});
	return el("label", {className: "field", dataset: tip(field.tip)}, label, input);
}

/**
 * Keep the other fields of a new model or version in step with its own file: a model's name, and the files that lie beside
 * it. What the person has typed in or cleared is theirs and stays. `files` has the file rows by field name, and `fields`
 * are those of the form.
 * Returns {settle, read}: `settle()` waits until the look for the file in the field is over, and `read()` gives the fields.
 */
function followModelFile(form, files, fields) {
	const own = files.get("glb");
	const isVersion = fields === VERSION_FIELDS;
	const name = isVersion ? null : form.elements.namedItem("name");
	/** The fields that are the person's own. */
	const byHand = new Set();
	/** The newest look: the file it is for, whether it failed, and the promise for its end. */
	let look = {source: "", isFailed: false, ended: Promise.resolve()};

	/** Look beside a file, and fill the other fields with what is there. Without an answer they are emptied. */
	function start(source) {
		const mine = {source, isFailed: false};
		look = mine;
		mine.ended = (source ? filesBeside(source) : Promise.resolve({})).then(
			(found) => fillsFromBeside(found, byHand, fields),
			(failure) => {
				// Adding the model says what is wrong with its file.
				console.warn(failure);
				mine.isFailed = true;
				return fillsFromBeside({}, byHand, fields);
			},
		).then((fills) => {
			if (look === mine) {
				Object.entries(fills).forEach(([field, path]) => files.get(field).write(path));
			}
		});
	}

	/** Take the file now in the field. */
	function takeFile() {
		const source = own.read();
		if (name && !byHand.has("name")) {
			name.value = source ? nameFromFile(source) : "";
		}
		files.get("blend")?.setOff(source && !isGlb(source) ? OFF.blend_of_glb : null);
		start(source);
	}

	own.listen(takeFile);
	name?.addEventListener("input", () => byHand.add("name"));
	// Typing counts at once, so that an answer cannot write over a field before the person has left it.
	for (const [field, row] of files) {
		if (row !== own) {
			row.listen(() => byHand.add(field));
			row.root.addEventListener("input", () => byHand.add(field));
		}
	}

	return {
		settle: async () => {
			if (look.isFailed) {
				start(look.source);
			}
			let waited;
			do {
				if (own.read() !== look.source) {
					takeFile();
				}
				waited = look;
				await waited.ended;
				// Another file may have been chosen while this was waited for, and then that one counts.
			} while (waited !== look || own.read() !== look.source);
		},
		read: () => {
			const answers = name ? {glb: own.read(), name: name.value.trim()} : {glb: own.read(), label: readFields(form).label};
			for (const [field, row] of files) {
				// A field that no look has answered for is left out, and the app then looks by itself.
				if (row !== own && (byHand.has(field) || !look.isFailed)) {
					answers[field] = row.read();
				}
			}
			return isVersion || isGlb(answers.glb) ? answers : {...answers, blend: ""};
		},
	};
}

/** Whether a path is that of a GLB. */
const isGlb = (path) => path.toLowerCase().endsWith(".glb");

/**
 * Show a form. `submit` gets the filled-in fields by name, a function that shows a line while it works, and one that says
 * whether the form is still open. It may throw, which keeps the form open with the reason.
 * `back` is what Cancel does, and `modelId` names the model the form is about.
 */
export function showForm({title, action, fields, values = {}, submit, back = closeDialog, modelId = null}) {
	/** The file rows by field name. */
	const files = new Map();
	const rows = fields.map((field) => buildField(field, values[field.name] ?? "", files, modelId));
	const error = el("p", {className: "form-error", role: "alert"});
	const working = el("p", {className: "dim", role: "status"});
	const cancel = el("button", {type: "button", textContent: "Cancel", dataset: tip("form_cancel")});
	const dataset = tip(action === "Add" ? "form_add" : "form_save");
	const send = el("button", {className: "primary", textContent: action, dataset});
	const buttons = el("div", {className: "form-buttons"}, cancel, send);
	const form = el("form", {}, el("h2", {textContent: title}), ...rows, error, working, buttons);
	const follower = files.has("glb") ? followModelFile(form, files, fields) : null;
	const isOpen = () => form.isConnected;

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
			// Add may be pressed before the files beside the model's own have been found.
			await follower?.settle();
			if (!isOpen()) {
				return;
			}
			const answers = follower ? follower.read() : readFields(form);
			await submit(answers, (text) => {
				working.textContent = text;
			}, isOpen);
			// Closed meanwhile, another window may be open now, and that one stays.
			if (isOpen()) {
				closeDialog();
			}
		}
		catch (failure) {
			// Shown here because the form covers the page and the cause is in one of its fields.
			sayFailure(form, error, failure);
		}
		finally {
			sending = false;
			working.textContent = "";
			setOff(send, null);
		}
	};
	openDialog(form, modelId);
	form.querySelector("input").focus();
}
