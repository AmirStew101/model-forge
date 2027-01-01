// The Notes tab: write a note on the selected clip at the frame or range in view, and work through the list.

import {addNote, changeNote, removeNote} from "./actions.js";
import {cancelJob} from "./ai_actions.js";
import {askFirst} from "./ask_first.js";
import {el, formatDate, formatFrames, isOff, setOff, tip, workText} from "./dom.js";
import {showTab} from "./layout.js";
import {setMenu} from "./menu.js";
import {aiReason} from "./off.js";
import {selectedFrames, selectParts} from "./parts.js";
import {sendNote} from "./send_note.js";
import {seekClipFrame} from "./player.js";
import {
	clipNotes,
	currentFrame,
	guarded,
	isActive,
	noteJob,
	setState,
	state,
	toSourceFrame,
	watch,
} from "./state.js";
import {OFF} from "./tips_text.js";

/** Label of each note status. */
const STATUSES = [["open", "Open"], ["in_work", "In work"], ["done", "Done"]];

/** The note being edited as {id, text, frames, from}, or null; `from` is how it was. It outlives a new drawing of the list. */
let editing = null;

/** The fields a new note is written in, about a clip and about the model, set when the tabs are built. */
const noteFields = {clip: null, model: null};

/** Unsaved text by model and clip, so a half-written note never moves to another clip. */
const drafts = new Map();

/**
 * Whether a note is half-written anywhere, also on a clip or a model that is not in view: a new one with words in it, or
 * one whose words or frames are being changed. One on a model that is gone can no longer be added and does not count.
 */
export function hasUnsentNote() {
	const isThere = (key) => state.models?.some(({id}) => key.startsWith(`${id}/`)) ?? true;
	const words = ({text, frames}) => `${frames.join()} ${text}`;
	const isEdited = editing !== null && words(editing) !== words(editing.from);
	return isEdited || [...drafts].some(([key, text]) => text.trim() !== "" && isThere(key));
}

/** The clip that notes in a tab are about, or null for the model itself, which is also meant when there is no clip. */
const subject = (onModel) => (onModel ? null : state.clipName);

/** Key of the draft in a tab. */
const draftKey = (onModel) => `${state.model?.id}/${subject(onModel) ?? ""}`;

/** The frame in view as [first, last], in the version's own timing. */
function frameInView() {
	const frame = Math.round(toSourceFrame(currentFrame()));
	return [frame, frame];
}

/** Write the frames of a note, such as "Frame 18" or "Frames 18–22". */
function framesText([first, last]) {
	if (first === null) {
		return "Whole clip";
	}
	return `${first === last ? "Frame" : "Frames"} ${formatFrames(first, last)}`;
}

/**
 * Put the cursor in the field for a new note, in the Notes tab or, with `onModel`, in the Model tab. `lead` is put in as
 * the first line.
 */
export function startNote(lead = "", onModel = false) {
	const field = onModel ? noteFields.model : noteFields.clip;
	showTab(onModel ? "model" : "notes");
	if (lead) {
		field.value = `${lead}\n${field.value}`;
		field.dispatchEvent(new Event("input"));
	}
	field.focus();
	field.setSelectionRange(field.value.length, field.value.length);
}

/** Build the chip of a part a note is about. A press selects `names`. */
function buildChip(name, names) {
	const chip = el("button", {type: "button", className: "chip", textContent: name, dataset: tip("note_part")});
	chip.onclick = () => selectParts(names);
	return chip;
}

/** Build the form for a new note and keep what it is about up to date. With `onModel` that is always the model. */
function buildForm(onModel) {
	const clip = el("span", {className: "target-clip"});
	const frames = el("span", {className: "target-frames"});
	const clearRange = el("button", {
		type: "button",
		className: "quiet",
		textContent: "×",
		"aria-label": "Clear section",
		dataset: tip("clear_section"),
	});
	const chips = el("div", {className: "chips"});
	const text = el("textarea", {rows: 3, "aria-label": "Note", placeholder: "Note", dataset: tip("note_text")});
	const save = el("button", {className: "primary", textContent: "Add note", dataset: tip("add_note")});
	const target = el("div", {className: "target", dataset: tip("note_target")}, clip, frames, clearRange);
	const form = el("form", {className: "note-form"}, target, chips, text, save);

	/** Write which clip and frames the note will be on. */
	function drawTarget() {
		const about = subject(onModel);
		clip.textContent = about ?? "The model";
		frames.textContent = about === null ? "" : framesText(selectedFrames());
		clearRange.hidden = about === null || state.range === null;
		chips.hidden = about === null;
		const missing = state.model === null ? OFF.no_model : null;
		setOff(save, missing ?? (text.value.trim() === "" ? OFF.note_empty : null));
	}

	noteFields[onModel ? "model" : "clip"] = text;
	clearRange.onclick = () => setState({range: null});
	// Pausing keeps the note on the frame that was showing when the writing started.
	text.onfocus = () => setState({playing: false});
	text.oninput = () => {
		drafts.set(draftKey(onModel), text.value);
		drawTarget();
	};
	text.onkeydown = (event) => {
		if (event.key === "Enter" && event.ctrlKey) {
			event.preventDefault();
			form.requestSubmit();
		}
	};
	form.onsubmit = (event) => {
		event.preventDefault();
		if (isOff(save)) {
			return;
		}
		const key = draftKey(onModel);
		const isAboutModel = subject(onModel) === null;
		const where = isAboutModel ? [null, null] : selectedFrames();
		setOff(save, OFF.busy);
		guarded(async () => {
			await addNote(text.value.trim(), where, isAboutModel);
			drafts.delete(key);
			if (key === draftKey(onModel)) {
				text.value = "";
			}
		}).then(drawTarget);
	};

	watch(["model", "clipName"], () => {
		text.value = drafts.get(draftKey(onModel)) ?? "";
	});
	watch(["model", "clipName", "range", "wholeClip", "time", "retime"], drawTarget);
	watch(["parts"], () => chips.replaceChildren(...state.parts.map((name) => buildChip(name, [name]))));
	return form;
}

/** Build the form that edits a note's words and frames. `redraw` draws the list again. */
function buildEditor(note, redraw) {
	const text = el("textarea", {rows: 3, value: editing.text, "aria-label": "Note", dataset: tip("note_text")});
	const frames = el("span", {className: "target-frames", textContent: framesText(editing.frames)});
	const useFrame = el("button", {type: "button", textContent: "Use current frame", dataset: tip("use_frame")});
	const useRange = el("button", {type: "button", textContent: "Use the section", dataset: tip("use_section")});
	const save = el("button", {className: "primary", textContent: "Save", dataset: tip("note_save")});
	const cancel = el("button", {type: "button", textContent: "Cancel", dataset: tip("note_cancel")});
	const form = el(
		"form",
		{},
		text,
		// A note about the model has no frames.
		el("div", {className: "note-frames", hidden: note.clip === null}, frames, useFrame, useRange),
		el("div", {className: "note-buttons"}, cancel, save),
	);

	/** Put the note on other frames once it is saved. */
	function setFrames(chosen) {
		editing.frames = chosen;
		frames.textContent = framesText(chosen);
	}

	useRange.dataset.useRange = "";
	setOff(useRange, state.range === null ? OFF.no_section : null);
	useFrame.onclick = () => setFrames(frameInView());
	useRange.onclick = () => setFrames(selectedFrames());
	text.oninput = () => {
		editing.text = text.value;
	};
	cancel.onclick = () => {
		editing = null;
		redraw();
	};
	form.onsubmit = (event) => {
		event.preventDefault();
		const {text: words, frames: [first, last]} = editing;
		if (!words.trim()) {
			return;
		}
		guarded(async () => {
			await changeNote(note.id, {text: words.trim(), frame_start: first, frame_end: last});
			editing = null;
			redraw();
		});
	};
	return form;
}

/** Why the AI's last work on a note failed, or null when it did not. The job itself is only listed for a while. */
function failureText(note) {
	if (note.last_result !== "failed") {
		return null;
	}
	return noteJob(note)?.error ?? "The last AI edit failed";
}

/**
 * Build the part of a card that deals with the AI: the button that sends the note, or the running work with its time.
 * Returns the element and `draw`, which brings it up to date; `status` is hidden while the AI holds the note.
 */
function buildAiRow(note, status) {
	const again = note.last_result === "rejected";
	const send = el("button", {
		textContent: again ? "Send again" : "Send to AI",
		dataset: tip(again ? "send_again" : "send_ai"),
	});
	const working = el("span", {className: "ai-working", dataset: tip("ai_working")});
	const cancel = el("button", {className: "quiet", textContent: "Cancel", dataset: tip("ai_cancel")});
	const failure = el("p", {className: "note-error", dataset: tip("ai_failed")});
	const root = el("div", {className: "note-ai"}, failure, send, working, cancel);

	/** Whether a press is still being sent. */
	let sending = false;

	/** Show what the note's job is doing now. */
	function draw() {
		const job = noteJob(note);
		const active = job !== undefined && isActive(job);
		const reason = active ? null : failureText(note);
		status.hidden = active;
		cancel.hidden = !active;
		working.hidden = !active;
		working.textContent = active ? workText(job) : "";
		send.hidden = active || note.status !== "open";
		setOff(send, aiReason() ?? (sending ? OFF.busy : null));
		failure.hidden = reason === null;
		failure.textContent = reason ?? "";
		root.hidden = send.hidden && !active && reason === null;
	}

	send.onclick = async () => {
		sending = true;
		draw();
		await guarded(() => sendNote(note));
		sending = false;
		draw();
	};
	cancel.onclick = async () => {
		setOff(cancel, OFF.busy);
		await guarded(() => cancelJob(noteJob(note)));
		// The job ends a moment later, which takes the button away.
		setOff(cancel, null);
	};
	draw();
	return {root, draw};
}

/** Build a line the user wrote when turning a result down, with when it was. */
function buildReply(reply) {
	const when = el("small", {textContent: formatDate(reply.created)});
	return el("p", {className: "reply", dataset: tip("note_reply")}, reply.text, when);
}

/** Why a note cannot be sent to the AI, or null. */
function sendReason(note) {
	return note.status === "done" ? OFF.note_done : aiReason();
}

/**
 * What the right-click menu of a note holds. `startEditing` turns its card into the form, and
 * `askDelete` asks on the card whether it may go.
 */
function noteMenu(note, startEditing, askDelete) {
	/** An entry that changes some fields of the note. */
	const change = (name, fields, off = null) => ({tip: name, off, run: () => guarded(() => changeNote(note.id, fields))});
	const [frame] = frameInView();
	const [first, last] = selectedFrames();
	const onFrames = [
		change("use_frame", {frame_start: frame, frame_end: frame}),
		change("use_section", {frame_start: first, frame_end: last}, state.range ? null : OFF.no_section),
	];
	const again = note.last_result === "rejected";
	return [
		{tip: again ? "send_again" : "send_ai", off: sendReason(note), run: () => guarded(() => sendNote(note))},
		"line",
		{tip: "note_edit", run: startEditing},
		...(note.clip === null ? [] : onFrames),
		"line",
		change("note_done", {status: "done"}, note.status === "done" ? OFF.already_done : null),
		change("note_open", {status: "open"}, note.status === "open" ? OFF.already_open : null),
		"line",
		{tip: "note_delete", run: askDelete},
	];
}

/** Build the card of one note. Returns the element and `drawAi`, to call when the jobs have changed. */
function buildCard(note, redraw) {
	if (editing?.id === note.id) {
		return {root: el("article", {className: `note ${note.status}`}, buildEditor(note, redraw)), drawAi: () => {}};
	}

	const first = note.frame_start;
	const whole = note.clip === null ? "The model" : "Whole clip";
	const frames = first === null ? whole : formatFrames(first, note.frame_end);
	const seek = el("button", {className: "note-frame", textContent: frames, dataset: tip("note_frame")});
	const status = el("select", {"aria-label": "Status", dataset: tip("note_status")});
	const edit = el("button", {className: "quiet", textContent: "Edit", dataset: tip("note_edit")});
	const remove = el("button", {className: "quiet", textContent: "Delete", dataset: tip("note_delete")});
	const text = el("p", {textContent: note.text, dataset: tip("note_words")});
	const version = el("span", {className: "dim", textContent: `v${note.version}`, dataset: tip("note_version")});
	const bones = note.scope?.bones ?? [];
	const chips = el("div", {className: "chips"}, ...bones.map((name) => buildChip(name, bones)));
	const ai = buildAiRow(note, status);
	const root = el(
		"article",
		{className: `note ${note.status}`},
		el("div", {className: "note-head"}, seek, version, status),
		chips,
		text,
		...(note.replies ?? []).map(buildReply),
		ai.root,
		el("div", {className: "note-buttons"}, edit, remove),
	);

	status.append(...STATUSES.map(([value, label]) => el("option", {value, textContent: label})));
	status.value = note.status;
	status.onchange = async () => {
		await guarded(() => changeNote(note.id, {status: status.value}));
		status.value = state.notes.find((entry) => entry.id === note.id)?.status ?? note.status;
	};
	const nowhere = note.clip === null ? OFF.note_on_model : OFF.note_whole_clip;
	setOff(seek, first === null ? nowhere : null);
	seek.onclick = () => seekClipFrame(first);
	text.onclick = () => {
		if (first !== null) {
			seekClipFrame(first);
		}
	};

	/** Turn the card into the form that edits the note. */
	function startEditing() {
		const frames = [first, note.frame_end];
		editing = {id: note.id, text: note.text, frames, from: {text: note.text, frames}};
		redraw();
	}

	edit.onclick = startEditing;
	// A note cannot be brought back.
	const askDelete = askFirst(remove, {
		question: "Confirm delete",
		tipName: "note_delete_confirm",
		run: () => guarded(() => removeNote(note.id)),
	});
	setMenu(root, () => noteMenu(note, startEditing, askDelete));
	return {root, drawAi: ai.draw};
}

/** Build the Notes tab. */
export function buildNotes(root) {
	buildNoteList(root, false);
}

/** Build the form for a new note and the list of those there are: on the selected clip, or on the model itself. */
export function buildNoteList(root, onModel) {
	const list = el("div", {className: "note-list"});

	/** Cards of the notes showing. */
	let cards = [];

	/** Draw the notes of the selected clip. */
	function drawList() {
		cards = clipNotes(subject(onModel)).map((note) => buildCard(note, drawList));
		list.replaceChildren(...cards.map((card) => card.root));
		if (cards.length === 0) {
			list.append(el("p", {className: "empty", textContent: "No notes"}));
		}
	}

	root.append(buildForm(onModel), list);
	watch(["clipName", "notes"], drawList);
	// Only the AI's part changes with the jobs, so a press on another button is never lost to a new drawing.
	watch(["jobs", "pending", "applying", "setup"], () => cards.forEach((card) => card.drawAi()));
	watch(["range"], () => {
		const button = list.querySelector("[data-use-range]");
		if (button) {
			setOff(button, state.range === null ? OFF.no_section : null);
		}
	});
}
