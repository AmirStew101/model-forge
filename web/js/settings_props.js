// The Props tab of Settings: adding a prop, the list of those there are, those the app has found in the model's folders,
// and the ones the events file still asks for.

import {changeModel} from "./actions.js";
import {findProps} from "./api.js";
import {askFirst} from "./ask_first.js";
import {buildBoneSelect} from "./bones.js";
import {browse} from "./browse.js";
import {buildDropdown, buildText} from "./controls.js";
import {closeDialog} from "./dialogs.js";
import {el, setOff, tip} from "./dom.js";
import {buildFileRow, fileName, folderOf} from "./file_row.js";
import {placeReason} from "./off.js";
import {buildShowPicker} from "./panel_props.js";
import {startPlacing} from "./place.js";
import {addProp, addPropsFromEvents, changeProp, missingProps, removeProp} from "./props.js";
import {afterPress, keepFocus} from "./redraw.js";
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
	const found = el("div");
	const events = el("div");
	const folder = el("div");
	/** What the app found, as findProps gives it, null when it cannot say, and undefined while it is looking. */
	let finds;
	/** Id of the prop whose row is open, or null, and the ids of those just added. */
	let opened = null;
	let marked = new Set();
	/** The button that removes each prop, by the prop's id. */
	const removeButtons = new Map();
	head.append(add);
	root.append(form, list, found, events, folder);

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
		afterPress(() => {
			drawNow();
			list.querySelector(".new")?.scrollIntoView({block: "nearest"});
		});
		setTimeout(() => {
			marked = new Set();
			list.querySelectorAll(".new").forEach((row) => row.classList.remove("new"));
		}, MARKED_MILLISECONDS);
	}

	/** Look for props again. When that fails the rest of the tab works all the same. */
	async function look() {
		try {
			finds = await findProps(state.model.id);
		}
		catch (error) {
			console.error(error);
			// The bar says it already when the app is too old to look. Otherwise another folder can still be chosen.
			const given = state.model.props_folder ?? null;
			finds = error.isOlderApp ? null : {placed: [], beside: [], folder: given, problem: error.message};
		}
	}

	/** Where a file or a folder is looked for first: in the folder given for the props, or else in the model's own. */
	const near = () => finds?.folder ?? folderOf(state.model.source.glb);

	/** Open the form for a new prop. `glb` is its file when that is known already, and `title` its name. */
	function openForm({title = "", glb = ""} = {}) {
		const name = buildText({placeholder: "Such as sword"});
		const file = buildFileRow({ext: [".glb"], title: "Choose the prop’s file", placeholder: "Its GLB file", near});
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
		name.write(title);
		file.write(glb);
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
				await look();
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
		form.scrollIntoView({block: "nearest"});
		(glb ? bone.root.querySelector("input") : name.root).focus();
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

	/**
	 * The button that removes a prop. It asks first. Each new row of the prop gets the same one, so a list that is drawn
	 * again while it asks does not take the question back.
	 */
	function removeButton(prop) {
		if (!removeButtons.has(prop.id)) {
			const remove = buildButton("prop_remove");
			askFirst(remove, {
				question: "Confirm remove",
				tipName: "prop_remove_confirm",
				run: async () => {
					const error = remove.closest(".prop-row").querySelector(":scope > .form-error");
					if (await attempt(remove, error, () => removeProp(prop))) {
						await look();
						draw();
					}
				},
			});
			removeButtons.set(prop.id, remove);
		}
		return removeButtons.get(prop.id);
	}

	/** Build the row of one prop. */
	function buildRow(prop) {
		const isOpen = opened === prop.id;
		const change = buildButton(isOpen ? "prop_done" : "prop_change");
		const remove = removeButton(prop);
		const place = buildButton("prop_place");
		const picker = buildShowPicker(prop);
		const error = el("p", {className: "form-error", role: "alert"});
		Object.entries({change, remove, place, picker}).forEach(([name, control]) => {
			control.dataset.keep = `${prop.id} ${name}`;
		});
		setOff(place, placeReason(prop));
		place.onclick = () => {
			closeDialog();
			startPlacing(prop);
		};
		change.setAttribute("aria-expanded", String(isOpen));
		change.onclick = () => {
			opened = isOpen ? null : prop.id;
			draw();
		};
		const line = el(
			"div",
			{className: "prop-line"},
			el("b", {textContent: prop.name}),
			el("span", {className: "dim", textContent: prop.file_name ? `on ${prop.bone} · ${prop.file_name}` : `on ${prop.bone}`}),
			el("span", {className: "prop-line-buttons"}, picker, place, change, remove),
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

	/**
	 * Build the row of something that is no prop yet: its name, what is known about it and the button that adds it.
	 * `run` adds it at a press; without one the button is left to the caller. Without a button it cannot be added.
	 */
	function buildFind(tipName, name, about, path, button, run = null) {
		const error = el("p", {className: "form-error", role: "alert"});
		if (run) {
			button.onclick = () => addFinds(button, error, run);
		}
		const line = el(
			"div",
			{className: "prop-line"},
			el("b", {textContent: name}),
			el("span", {className: "dim", textContent: about}),
			button ? el("span", {className: "prop-line-buttons"}, button) : null,
		);
		return el("div", {className: "prop-row", dataset: tip(tipName, path)}, line, error);
	}

	/** Add props with `run`, and show them in the list. `run` returns false when nothing was chosen after all. */
	async function addFinds(button, error, run) {
		const before = new Set(state.props.map((prop) => prop.id));
		let isAdded = true;
		const worked = await attempt(button, error, async () => {
			isAdded = (await run()) !== false;
		});
		if (worked && isAdded) {
			await look();
			showNew(before);
		}
	}

	/** Build the block of what the app found that is no prop yet, or nothing. */
	function buildFound() {
		const placed = (finds?.placed ?? []).filter((find) => find.glb && !find.added);
		const beside = finds?.beside ?? [];
		if (placed.length + beside.length === 0) {
			return [];
		}
		const placedRows = placed.map(({thing, glb, bones}) => {
			if (bones.length === 0) {
				return buildFind("prop_no_bone", thing, fileName(glb), glb, null);
			}
			const about = `on ${bones.join(" and ")} · ${fileName(glb)}`;
			const button = buildButton("prop_found_add");
			return buildFind("prop_found", thing, about, glb, button, () => addPropsFromEvents({[thing]: glb}));
		});
		const besideRows = beside.map(({name, glb}) => {
			const button = buildButton("prop_beside_add");
			button.onclick = () => openForm({title: name, glb});
			return buildFind("prop_beside", name, fileName(glb), glb, button);
		});
		const head = [el("h4", {textContent: "Found"})];
		const error = el("p", {className: "form-error", role: "alert"});
		if (placed.filter(({bones}) => bones.length > 0).length > 1) {
			const all = buildButton("props_found_add", "primary");
			all.onclick = () => addFinds(all, error, () => addPropsFromEvents());
			head.push(all);
		}
		return [
			el("div", {className: "block-head"}, ...head),
			el("div", {className: "card rows"}, ...placedRows, ...besideRows),
			error,
		];
	}

	/** Build the block of the things the events file names that have no prop and no file, or nothing. */
	function buildEvents() {
		if (finds === undefined) {
			return [];
		}
		const placed = new Map((finds?.placed ?? []).map((find) => [find.thing, find]));
		const lacking = [...placed.values()].filter((find) => !find.glb && !find.added).map((find) => find.thing);
		// A file with the thing's own name is offered under Found already.
		const offered = new Set((finds?.beside ?? []).map((find) => find.name));
		const held = missingProps().filter((name) => !placed.has(name) && !offered.has(name));
		const names = [...new Set([...lacking, ...held])].sort();
		if (names.length === 0) {
			return [];
		}
		const rows = names.map((name) => {
			const bones = placed.get(name)?.bones ?? [];
			if (placed.has(name) && bones.length === 0) {
				return buildFind("prop_no_bone", name, "", "", null);
			}
			const about = bones.length > 0 ? `on ${bones.join(" and ")}` : "";
			/** Whether the app has looked and the events file does not say where this sits, so the person has to. */
			const isLoose = finds !== null && !finds.problem && !placed.has(name);
			return buildFind(isLoose ? "prop_loose" : "prop_named", name, about, "", buildButton("prop_choose_file"), async () => {
				const title = `Choose the file of ${name}`;
				const glb = await browse({title, want: "file", ext: [".glb"], start: near()});
				if (glb === null) {
					return false;
				}
				if (isLoose) {
					openForm({title: name, glb});
					return false;
				}
				return addPropsFromEvents({[name]: glb});
			});
		});
		return [
			el("h4", {textContent: "From the events file"}),
			el("p", {className: "hint", textContent: "The events file names these, but no file was found for them."}),
			el("div", {className: "card rows"}, ...rows),
		];
	}

	/** Build the row under the lists that gives the app one more folder to look in, once it has said what it knows of. */
	function buildFolder() {
		if (!finds) {
			return [];
		}
		const choose = buildButton("props_folder");
		const clear = buildButton("props_folder_clear");
		const error = el("p", {className: "form-error", role: "alert"});

		/** Keep another folder, or none, and look again. */
		async function keep(button, path) {
			const kept = await attempt(button, error, async () => {
				await changeModel({props_folder: path});
				await look();
			});
			if (kept) {
				draw();
			}
		}

		choose.onclick = async () => {
			const title = "Choose a folder with this model’s props";
			const path = await browse({title, want: "folder", start: near()});
			if (path !== null) {
				await keep(choose, path);
			}
		};
		clear.onclick = () => keep(clear, "");
		const path = finds.folder && el("span", {
			className: "dim prop-folder",
			textContent: finds.folder,
			dataset: tip("props_folder_now"),
		});
		const problem = finds.problem ? el("p", {className: "problem", textContent: finds.problem}) : null;
		const line = el("div", {className: "prop-line props-look"}, choose, path, finds.folder ? clear : null);
		const textContent = "Only the first 50 files of a folder are looked at.";
		const more = finds.more ? el("p", {className: "hint", textContent}) : null;
		return [problem, line, more, error].filter(Boolean);
	}

	/** Draw everything but the form. */
	function drawNow() {
		keepFocus(root, () => {
			list.replaceChildren(...buildList());
			found.replaceChildren(...buildFound());
			events.replaceChildren(...buildEvents());
			folder.replaceChildren(...buildFolder());
		});
	}

	/** Draw it again. A name typed for a group is kept by the press on the next button, which has to stay for that long. */
	function draw() {
		afterPress(drawNow);
	}

	add.onclick = () => openForm();
	draw();
	look().then(draw);
}
