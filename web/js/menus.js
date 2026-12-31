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
import {resetPanel, resetPanels, showTab} from "./layout.js";
import {checkReason, clipReason, compareReason, makeCurrentReason, retimeReason, sendGameReason} from "./off.js";
import {startNote} from "./panel_notes.js";
import {addParts, clearSelection, describeParts, selectParts, withChildren} from "./parts.js";
import {seekClipFrame, seekFrame} from "./player.js";
import {PROP_MODES, setPropModes, visibleProps} from "./props.js";
import {showSettings} from "./settings_dialog.js";
import {isMovable, previewClip, takeHold} from "./retime.js";
import {currentFrame, guarded, lastFrame, setState, state, toClockFrame, toSourceFrame, versionEntry} from "./state.js";
import {OFF} from "./tips_text.js";

/** What can be switched on in the view: the state's name, which is also the description's. */
export const VIEW_SWITCHES = ["follow", "skeleton", "balance", "clay", "wireframe"];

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

/** Entry that lists only the faults naming the selected parts. */
function checkPartEntry() {
	return {
		tip: "menu_check_part",
		off: state.parts.length === 0 ? OFF.no_part : null,
		run: () => {
			setState({faultFilter: true});
			showTab("faults");
		},
	};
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

/** Menu of a part in the list. */
export function partMenu(name) {
	return [
		{tip: "menu_part_select", run: () => selectParts([name])},
		{tip: "menu_part_add", run: () => addParts([name])},
		{tip: "menu_part_children", run: () => selectParts(withChildren(name))},
		"line",
		{
			tip: "menu_part_note",
			off: clipReason(),
			run: () => {
				selectParts([name]);
				startNote();
			},
		},
		{
			...checkPartEntry(),
			off: null,
			run: () => {
				selectParts([name]);
				checkPartEntry().run();
			},
		},
	];
}

/** Menu of the 3D view. `resetView` puts the camera back, and `part` is the one under the pointer or null. */
export function viewMenu(resetView, part) {
	const cameras = ["free", "front", "behind", "side"].map((camera) => ({
		tip: `camera_${camera}`,
		pressed: state.camera === camera,
		run: () => setState({camera}),
	}));
	return [
		part && {tip: "menu_part_select", label: `Select ${part}`, run: () => selectParts([part])},
		part && {tip: "menu_part_add", label: `Add ${part} to the selection`, run: () => addParts([part])},
		{
			tip: "clear_selection",
			label: "Clear selection",
			off: state.parts.length === 0 ? OFF.no_selection : null,
			run: clearSelection,
		},
		"line",
		{
			tip: part || state.parts.length > 0 ? "menu_part_note" : "menu_note_here",
			label: notePartLabel(part),
			off: clipReason(),
			run: () => {
				if (part && !state.parts.includes(part)) {
					selectParts([part]);
				}
				startNote();
			},
		},
		{tip: "menu_note_model", run: () => startNote("", true)},
		checkPartEntry(),
		"line",
		...cameras,
		"line",
		...VIEW_SWITCHES.map((name) => ({tip: name, pressed: state[name], run: () => setState({[name]: !state[name]})})),
		{tip: "reset_view", run: resetView},
		"line",
		...propEntries(),
	];
}

/** Label of the view's note entry: about the part under the pointer, the selected ones, or only the frame. */
function notePartLabel(part) {
	const parts = part && !state.parts.includes(part) ? [part] : state.parts;
	return parts.length > 0 ? `Add note about ${describeParts(parts, 2)}` : "Add note at this frame";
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
	];
}

/** Menu of a fault, on the timeline or in the list. */
export function faultMenu(fault) {
	const off = fault.frames === null ? OFF.fault_whole_clip : null;
	return [
		{tip: "menu_go", off, run: () => seekClipFrame(fault.frames[0])},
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
