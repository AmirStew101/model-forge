// The Props tab of Settings: adding a prop, the list of those there are, and the ones the events file still asks for.

import {buildBoneSelect} from "./bones.js";
import {buildDropdown, buildText} from "./controls.js";
import {el, setOff, tip} from "./dom.js";
import {buildFileRow, fileName} from "./file_row.js";
import {addProp, addPropsFromEvents, changeProp, missingProps, removeProp} from "./props.js";
import {state} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/** How long a new row stays marked, in milliseconds. */
const MARKED_MILLISECONDS = 2500;

/** Build a button named after its description. */
function buildButton(name, className = "") {
	return el("button", {type: "button", className, textContent: TIPS[name].name, dataset: tip(name)});
}

/** Build a line of a form: what it asks for and the control. */
function buildField(tipName, control) {
	const name = el("span", {className: "setting-name", textContent: TIPS[tipName].name});
	return el("div", {className: "setting", dataset: tip(tipName)}, name, control.root);
}

/** Build the dropdown of the groups: those in use, those the events name, and one of the user's own. */
function buildGroupSelect(first = []) {
	const names = new Set([...state.props.map((prop) => prop.group), ...missingProps()]);
	const options = [...names].sort().map((name) => ({value: name, label: name}));
	return buildDropdown([...first, ...options], "New group…");
}

/** Build the Props tab. The button that adds a prop goes in its head. */
export function buildProps(root, _settings, head) {
	const add = buildButton("prop_new", "primary");
	const form = el("div");
	const list = el("div");
	const events = el("div");
	/** Id of the prop whose row is open, or null, and the ids of those just added. */
	let opened = null;
	let marked = new Set();
	head.append(add);
	root.append(form, list, events);

	/** Do something, showing in `error` why it did not work. Returns whether it did. */
	async function attempt(button, error, run) {
		setOff(button, OFF.busy);
		error.textContent = "";
		try {
			await run();
			return true;
		}
		catch (failure) {
			error.textContent = failure.message;
			return false;
		}
		finally {
			setOff(button, null);
		}
	}

	/** Draw the list again with the props that were not there before `before` marked for a moment. */
	function showNew(before) {
		marked = new Set(state.props.filter((prop) => !before.has(prop.id)).map((prop) => prop.id));
		draw();
		list.querySelector(".new")?.scrollIntoView({block: "nearest"});
		setTimeout(() => {
			marked = new Set();
			list.querySelectorAll(".new").forEach((row) => row.classList.remove("new"));
		}, MARKED_MILLISECONDS);
	}

	/** Open the form for a new prop. */
	function openForm() {
		const name = buildText({placeholder: "Such as sword"});
		const file = buildFileRow({ext: [".glb"], title: "Choose the prop’s file", placeholder: "Its GLB file"});
		const bone = buildBoneSelect();
		const group = buildGroupSelect([{value: "", label: "Same as its name"}]);
		const error = el("p", {className: "form-error", role: "alert"});
		const send = buildButton("prop_add", "primary");
		const cancel = buildButton("prop_cancel");

		/** The first thing that is still missing, or null. */
		function missing() {
			if (!name.read()) {
				return OFF.prop_needs_name;
			}
			if (!file.read()) {
				return OFF.prop_needs_file;
			}
			return bone.read() ? null : OFF.prop_needs_bone;
		}

		/** Bring the button up to date with the fields. */
		const check = () => setOff(send, missing());

		group.write("");
		[file, bone, group].forEach((control) => control.listen(() => {
			// A file's name is a good first name for the prop.
			if (control === file && !name.read()) {
				name.write(fileName(file.read()).replace(/\.glb$/i, ""));
			}
			check();
		}));
		name.root.oninput = check;
		cancel.onclick = closeForm;
		send.onclick = async () => {
			const before = new Set(state.props.map((prop) => prop.id));
			const fields = {name: name.read(), glb: file.read(), bone: bone.read()};
			if (group.read()) {
				fields.group = group.read();
			}
			if (await attempt(send, error, () => addProp(fields))) {
				closeForm();
				showNew(before);
			}
		};
		form.replaceChildren(el(
			"section",
			{className: "card"},
			el("h4", {textContent: "Add a prop"}),
			buildField("prop_name", name),
			buildField("prop_glb", file),
			buildField("prop_bone", bone),
			buildField("prop_group", group),
			error,
			el("div", {className: "form-buttons"}, cancel, send),
		));
		check();
		setOff(add, OFF.prop_form_open);
		name.root.focus();
	}

	/** Close the form for a new prop. */
	function closeForm() {
		form.replaceChildren();
		setOff(add, null);
	}

	/** Build what an open row shows: the bone and the group, each kept when it is changed. */
	function buildDetails(prop) {
		const error = el("p", {className: "form-error", role: "alert"});
		const bone = buildBoneSelect();
		const group = buildGroupSelect();
		for (const [name, control] of [["bone", bone], ["group", group]]) {
			control.write(prop[name]);
			control.listen(async () => {
				error.textContent = "";
				try {
					await changeProp(prop, {[name]: control.read()});
					draw();
				}
				catch (failure) {
					error.textContent = failure.message;
					control.write(prop[name]);
				}
			});
		}
		return el("div", {className: "prop-details"}, buildField("prop_bone", bone), buildField("prop_group", group), error);
	}

	/** Build the row of one prop. */
	function buildRow(prop) {
		const isOpen = opened === prop.id;
		const change = buildButton(isOpen ? "prop_done" : "prop_change");
		const remove = buildButton("prop_remove");
		const error = el("p", {className: "form-error", role: "alert"});
		change.setAttribute("aria-expanded", String(isOpen));
		change.onclick = () => {
			opened = isOpen ? null : prop.id;
			draw();
		};
		remove.onclick = async () => {
			if (!remove.classList.contains("confirm")) {
				remove.classList.add("confirm");
				remove.textContent = "Confirm remove";
				remove.onblur = draw;
				return;
			}
			remove.onblur = null;
			if (await attempt(remove, error, () => removeProp(prop))) {
				draw();
			}
		};
		const line = el(
			"div",
			{className: "prop-line"},
			el("b", {textContent: prop.name}),
			el("span", {className: "dim", textContent: prop.file_name ? `on ${prop.bone} · ${prop.file_name}` : `on ${prop.bone}`}),
			el("span", {className: "prop-line-buttons"}, change, remove),
		);
		const className = marked.has(prop.id) ? "prop-row new" : "prop-row";
		return el("div", {className, dataset: tip("prop_row")}, line, isOpen ? buildDetails(prop) : null, error);
	}

	/** Build the list, with the props of a group together. */
	function buildList() {
		if (state.propsProblem) {
			return [el("p", {className: "problem", textContent: state.propsProblem})];
		}
		if (state.props.length === 0) {
			return [el("p", {className: "empty", textContent: "No props yet"})];
		}
		const groups = Map.groupBy(state.props, (prop) => prop.group);
		return [...groups].flatMap(([group, props]) => [
			el("h4", {textContent: group, dataset: tip("prop_group")}),
			el("div", {className: "card rows"}, ...props.map(buildRow)),
		]);
	}

	/** Build the block of the things the events file names that have no prop, or nothing. */
	function buildEvents() {
		const names = missingProps();
		if (names.length === 0) {
			return [];
		}
		const files = names.map(() => buildFileRow({ext: [".glb"], title: "Choose the prop’s file", placeholder: "No file yet"}));
		const send = buildButton("props_from_events", "primary");
		const error = el("p", {className: "form-error", role: "alert"});
		/** Bring the button up to date with the rows. */
		const check = () => setOff(send, files.some((file) => file.read()) ? null : OFF.no_event_file);
		const rows = files.map((file, index) => {
			file.listen(check);
			const name = el("span", {className: "setting-name", textContent: names[index]});
			return el("div", {className: "setting", dataset: tip("prop_named", names[index])}, name, file.root);
		});
		send.onclick = async () => {
			const before = new Set(state.props.map((prop) => prop.id));
			const given = names.map((name, index) => [name, files[index].read()]).filter(([, path]) => path);
			if (await attempt(send, error, () => addPropsFromEvents(Object.fromEntries(given)))) {
				showNew(before);
			}
		};
		check();
		return [el(
			"section",
			{className: "card"},
			el("h4", {textContent: "From the events file"}),
			el("p", {className: "hint", textContent: "The clips say these are held, but they have no file yet."}),
			...rows,
			error,
			el("div", {className: "form-buttons"}, send),
		)];
	}

	/** Draw the list and the block of the events file again. */
	function draw() {
		list.replaceChildren(...buildList());
		events.replaceChildren(...buildEvents());
	}

	add.onclick = openForm;
	draw();
}
