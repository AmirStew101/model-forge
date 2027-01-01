// What the right-click menus hold, one function for each thing that can be right-clicked. A note's is with its card.

import {
	checkClips,
	isPending,
	makeCurrent,
	otherVersions,
	selectClip,
	setCompare,
} from "./actions.js";
import {acceptResult, openPending} from "./ai_actions.js";
import {showRenameVersion} from "./dialogs.js";
import {versionName} from "./dom.js";
import {askToSend} from "./game.js";
import {applyEdit, waitingEdit} from "./hand_edits.js";
import {pickFault, setIgnored} from "./faults.js";
import {showFix} from "./fix_dialog.js";
import {redo, undo} from "./history.js";
import {resetPanel, resetPanels, showTab} from "./layout.js";
import {
	aboveReason,
	belowReason,
	checkReason,
	clipReason,
	compareReason,
	fixReason,
	heldReason,
	historyReason,
	makeCurrentReason,
	placeReason,
	poseReason,
	retimeReason,
	sendGameReason,
	switchReason,
} from "./off.js";
import {startNote} from "./panel_notes.js";
import {addParts, clearSelection, describeParts, selectAbove, selectBelow, selectParts} from "./parts.js";
import {isPlacing, isWhereItWas, putBack, startPlacing, stopPlacing} from "./place.js";
import {seekClipFrame, seekFrame} from "./player.js";
import {isPosing, posedParts, resetPosed, turnReason} from "./pose.js";
import {PROP_MODES, placedProp, propMode, setPropModes, visibleProps} from "./props.js";
import {showSettings} from "./settings_dialog.js";
import {isMovable, isRetiming, previewClip, takeHold} from "./retime.js";
import {
	activePose,
	clipFaults,
	currentFrame,
	guarded,
	lastFrame,
	setState,
	state,
	toClockFrame,
	toSourceFrame,
	versionEntry,
} from "./state.js";
import {OFF} from "./tips_text.js";

/** What can be switched on in the view: the state's name, which is also the description's. */
export const VIEW_SWITCHES = ["follow", "skeleton", "balance", "faultView", "clay", "wireframe"];

/** Copy a text for use in another program. */
function copy(text) {
	return guarded(() => navigator.clipboard.writeText(text));
}

/** Menu of a clip's row. */
export function clipMenu(clip) {
	return [
		{
			tip: "menu_play_clip",
			run: () => {
				selectClip(clip.name);
				setState({time: 0, playing: true});
			},
		},
		{
			tip: "menu_note_clip",
			run: () => {
				selectClip(clip.name);
				startNote();
			},
		},
		{tip: "menu_check_clip", off: checkReason(), run: () => guarded(() => checkClips([clip.name]))},
		{
			tip: "menu_compare_clip",
			off: compareReason(),
			run: () => {
				selectClip(clip.name);
				guarded(() => setCompare(state.otherVersion));
			},
		},
		"line",
		{tip: "menu_copy_name", run: () => copy(clip.name)},
	];
}

/** The parts a right click is about: all selected ones when `part` is one of them or null, or else that part alone. */
function targetsOf(part) {
	return part && !state.parts.includes(part) ? [part] : state.parts;
}

/** Entries that change which parts are selected, for a right click on a part or, with null, beside the model. */
function selectionEntries(part) {
	const targets = targetsOf(part);
	const isSelected = state.parts.includes(part);
	const isAlone = isSelected && state.parts.length === 1;
	return [
		part && !isAlone && {tip: "menu_part_select", label: `Select ${part}`, run: () => selectParts([part])},
		part && !isSelected && state.parts.length > 0 && {
			tip: "menu_part_add",
			label: `Add ${part} to the selection`,
			run: () => addParts([part]),
		},
		targets.length > 0 && {tip: "menu_part_below", off: belowReason(targets), run: () => selectBelow(targets)},
		targets.length > 0 && {tip: "menu_part_above", off: aboveReason(targets), run: () => selectAbove(targets)},
		{
			tip: "clear_selection",
			label: "Clear selection",
			off: state.parts.length === 0 ? OFF.no_selection : null,
			run: clearSelection,
		},
	];
}

/** Entries of Pose for the parts a right click is about: its switch and, while it is on, what its panel has. */
function poseEntries(targets) {
	if (targets.length === 0) {
		return [];
	}
	const isOther = targets !== state.parts;
	const isOn = isPosing();
	const modes = ["turn", "move"].map((mode) => ({
		tip: `pose_${mode}`,
		pressed: state.poseMode === mode,
		off: mode === "turn" ? turnReason() : null,
		run: () => setState({poseMode: mode}),
	}));
	return [
		{
			tip: "pose",
			pressed: isOn && !isOther,
			off: poseReason(targets),
			run: () => {
				if (isOther) {
					selectParts(targets);
				}
				setState({posing: isOther || !isOn});
			},
		},
		...(isOn ? modes : []),
		(isOn || activePose()) && {
			tip: "pose_reset",
			label: `Put ${describeParts(targets, 2)} back`,
			off: posedParts(targets).length === 0 ? OFF.not_posed : heldReason(),
			run: () => resetPosed(targets),
		},
	];
}

/** Entries for what is changed by hand: undo and redo and, while Retime or Pose is on, applying and dropping it. */
function editEntries() {
	const edit = waitingEdit();
	const isOn = edit !== undefined || isPosing() || isRetiming();
	const off = edit ? heldReason() : OFF.nothing_changed;
	return [
		isRetiming() && {tip: "retime", pressed: true, run: () => setState({retiming: false, selected: null})},
		{tip: "undo", off: historyReason(), run: undo},
		{tip: "redo", off: historyReason(true), run: redo},
		isOn && {tip: "edit_apply", off, run: applyEdit},
		isOn && {tip: "edit_discard", off, run: () => edit.discard()},
	];
}

/** Entries that write about what a right click on a part, or beside the model with null, is about. */
function noteEntries(part) {
	const targets = targetsOf(part);

	/** Select the parts, when the click was on another one. */
	function take() {
		if (targets !== state.parts) {
			selectParts(targets);
		}
	}

	return [
		{
			tip: targets.length > 0 ? "menu_part_note" : "menu_note_here",
			label: targets.length > 0 ? `Add note about ${describeParts(targets, 2)}` : "Add note at this frame",
			off: clipReason(),
			run: () => {
				take();
				startNote();
			},
		},
		part === null && {tip: "menu_note_model", run: () => startNote("", true)},
		targets.length > 0 && {
			tip: "menu_check_part",
			run: () => {
				take();
				setState({faultFilter: true});
				showTab("faults");
			},
		},
	];
}

/** Entries that show or hide the props: each one, and all of them. */
function propEntries() {
	const showing = new Set(visibleProps(toSourceFrame(currentFrame())));
	const each = state.props.map((prop) => ({
		tip: "menu_prop",
		label: prop.name,
		pressed: showing.has(prop),
		run: () => setPropModes([prop], showing.has(prop) ? "hidden" : "shown"),
	}));
	const all = PROP_MODES.map((mode) => ({tip: `props_${mode}`, run: () => setPropModes(state.props, mode)}));
	const manage = {tip: "props_manage", off: state.model ? null : OFF.no_model, run: () => showSettings("props")};
	return state.props.length > 0 ? [...each, "line", ...all, manage] : [manage];
}

/** Entries that place a prop and, while it is placed, what its panel has. */
function placeEntries(prop) {
	if (!isPlacing() || placedProp() !== prop) {
		return [{tip: "prop_place", label: `Place ${prop.name}`, off: placeReason(prop), run: () => startPlacing(prop)}];
	}
	const modes = ["move", "turn"].map((mode) => ({
		tip: `place_${mode}`,
		pressed: state.placeMode === mode,
		run: () => setState({placeMode: mode}),
	}));
	return [...modes, {tip: "place_back", off: isWhereItWas() ? OFF.not_placed : null, run: putBack}, {tip: "place_done", run: stopPlacing}];
}

/** Menu of a prop, in the view or in the list. In the view `resetView` puts the camera back. */
export function propMenu(prop, resetView = null) {
	return [
		...placeEntries(prop),
		"line",
		...PROP_MODES.map((mode) => ({tip: `prop_${mode}`, pressed: propMode(prop) === mode, run: () => setPropModes([prop], mode)})),
		"line",
		{tip: "undo", off: historyReason(), run: undo},
		{tip: "redo", off: historyReason(true), run: redo},
		"line",
		{tip: "props_manage", run: () => showSettings("props")},
		resetView && {tip: "reset_view", run: resetView},
	];
}

/** Menu of a part, in the list or on the model; null stands for a place beside the model, where the selection counts. */
export function partMenu(part) {
	return [
		...selectionEntries(part),
		"line",
		...poseEntries(targetsOf(part)),
		"line",
		...editEntries(),
		"line",
		...noteEntries(part),
	];
}

/** Menu of the panel of Pose. */
export function poseMenu() {
	return [...poseEntries(state.parts), "line", ...editEntries()];
}

/**
 * Menu of the 3D view. `resetView` puts the camera back, and `part` is the one under the pointer or null. On a part it is
 * about that part, and beside the model it also has what the view itself can do.
 */
export function viewMenu(resetView, part) {
	const reset = {tip: "reset_view", run: resetView};
	if (part) {
		return [...partMenu(part), "line", reset];
	}
	const cameras = ["free", "front", "behind", "side"].map((camera) => ({
		tip: `camera_${camera}`,
		pressed: state.camera === camera,
		run: () => setState({camera}),
	}));
	return [
		...partMenu(null),
		"line",
		...cameras,
		"line",
		...VIEW_SWITCHES.map((name) => ({
			tip: name,
			pressed: state[name],
			off: switchReason(name),
			run: () => setState({[name]: !state[name]}),
		})),
		reset,
		"line",
		...propEntries(),
	];
}

/** Mark a section of frames, whichever way round they are given. */
function setSection(first, last) {
	setState({range: [Math.min(first, last), Math.max(first, last)]});
}

/** Menu of a place on the timeline; `frame` is the one under the pointer. */
export function timelineMenu(frame) {
	const clip = previewClip();
	const frames = clip.beats.map((beat) => Math.round(beat.frame)).sort((first, second) => first - second);
	const before = frames.findLast((beat) => beat <= frame) ?? 0;
	const after = frames.find((beat) => beat > frame) ?? lastFrame();
	const held = clip.beats.findLast((beat) => beat.frame <= frame && isMovable(beat.source));
	const [start, end] = state.range ?? [frame, lastFrame()];
	return [
		{
			tip: "menu_note_here",
			run: () => {
				setState({playing: false, range: null});
				seekFrame(frame);
				startNote();
			},
		},
		{tip: "menu_note_section", off: state.range ? null : OFF.no_section, run: () => startNote()},
		"line",
		{tip: "menu_section_start", run: () => setSection(frame, Math.max(frame, end))},
		{tip: "menu_section_end", run: () => setSection(state.range ? Math.min(start, frame) : 0, frame)},
		{tip: "menu_section_between", run: () => setSection(before, after)},
		{tip: "clear_section", off: state.range ? null : OFF.no_section, run: () => setState({range: null})},
		"line",
		{
			tip: "menu_retime_from",
			off: retimeReason() ?? (held ? null : OFF.no_beat),
			run: () => takeHold(held.source),
		},
		{
			tip: "menu_first_hit",
			off: clip.first_hit === null ? OFF.no_hit : null,
			run: () => seekFrame(clip.first_hit * state.fps),
		},
		{tip: "menu_copy_frame", run: () => copy(`${state.clipName} frame ${frame}`)},
		"line",
		...editEntries(),
	];
}

/** Menu of a beat, given as previewClip has it. */
export function beatMenu(beat) {
	const frame = Math.round(beat.frame);
	const earlier = previewClip().beats.map((entry) => Math.round(entry.frame)).filter((entry) => entry < frame);
	return [
		{tip: "menu_go", run: () => seekFrame(frame)},
		{
			tip: "menu_retime_beat",
			off: retimeReason() ?? (isMovable(beat.source) ? null : OFF.first_beat),
			run: () => takeHold(beat.source),
		},
		{
			tip: "menu_section_before",
			off: frame === 0 ? OFF.first_beat : null,
			run: () => setSection(Math.max(0, ...earlier), frame),
		},
		"line",
		...editEntries(),
	];
}

/** Menu of a fault, on the timeline or in a list. `pick` gets the fault when the menu picks it. */
export function faultMenu(fault, pick = pickFault) {
	const isOpen = clipFaults().includes(fault);
	const isIgnored = (state.faults?.ignored?.[state.clipName] ?? []).includes(fault);
	return [
		{tip: "menu_pick_fault", run: () => pick(fault)},
		isOpen && fault.fix && {tip: "fault_fix", off: fixReason(fault), run: () => showFix(fault)},
		isOpen && {tip: "fault_ignore", run: () => guarded(() => setIgnored(fault, true))},
		isIgnored && {tip: "fault_unignore", run: () => guarded(() => setIgnored(fault, false))},
		{
			tip: "menu_note_fault",
			run: () => {
				if (fault.frames) {
					setState({range: null});
					seekClipFrame(fault.frames[0]);
				}
				startNote(`> ${fault.check}: ${fault.text}`);
			},
		},
		{tip: "menu_check_again", off: checkReason(), run: () => guarded(() => checkClips([state.clipName]))},
	];
}

/** Menu of a finding about the balance. */
export function findingMenu(finding) {
	return [
		{tip: "menu_go", run: () => seekClipFrame(finding.frames[0])},
		{
			tip: "menu_section_finding",
			run: () => setSection(...finding.frames.map((frame) => Math.round(toClockFrame(frame)))),
		},
		{
			tip: "menu_note_finding",
			run: () => {
				setState({range: null});
				seekClipFrame(finding.frames[0]);
				startNote(`> ${finding.text}`);
			},
		},
	];
}

/** Menu of a finding of the audit. `isMesh` says whether it is about a mesh that can be colored in the view. */
export function auditMenu(finding, isMesh) {
	return [
		{
			tip: "menu_show_mesh",
			off: isMesh ? null : OFF.not_a_mesh,
			run: () => setState({tintMesh: finding.where}),
		},
		{tip: "menu_note_finding", run: () => startNote(`> ${finding.where}: ${finding.text}`, true)},
	];
}

/** Menu of the version picker: what can be done with the version in view, and which others to put beside it. */
export function versionMenu() {
	if (!state.model) {
		return null;
	}
	const entry = versionEntry(state.version);
	const others = otherVersions(state.model, state.version).map((number) => ({
		tip: "menu_compare_this",
		label: `Compare with ${versionName(versionEntry(number))}`,
		run: () => guarded(() => setCompare(number)),
	}));
	return [
		{
			tip: "menu_make_current",
			label: `Make v${state.version} current`,
			off: makeCurrentReason(),
			run: () => guarded(makeCurrent),
		},
		{
			tip: "send_game",
			label: `Send v${state.version} to the game…`,
			off: isPending(entry) ? OFF.is_pending : sendGameReason(),
			run: () => guarded(() => askToSend(state.version)),
		},
		{tip: "menu_rename_label", off: isPending(entry) ? OFF.is_pending : null, run: () => showRenameVersion(entry)},
		"line",
		...others,
	];
}

/** Menu of a divider; `side` names its panel. */
export function dividerMenu(side) {
	return [
		{tip: "menu_reset_panel", run: () => resetPanel(side)},
		{tip: "reset_panels", run: resetPanels},
	];
}

/** Menu of the bar of a waiting result. `reject` starts rejecting it. */
export function resultMenu(reject) {
	return [
		{tip: "accept", run: () => guarded(acceptResult)},
		{tip: "reject", run: reject},
		{tip: "result_open", run: () => guarded(() => openPending())},
	];
}
