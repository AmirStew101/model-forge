// Why a control cannot be used right now, as the sentence its description shows. Null means it can be used.

import {isPending, otherVersions} from "./actions.js";
import {nextStep} from "./history.js";
import {kindBones, partsAbove, topParts, withPartsBelow} from "./parts.js";
import {activePose, activeRetime, isActive, isApplying, modelJob, ownClip, pickedFault, state, versionEntry} from "./state.js";
import {KIND_WORDS, OFF, TIPS} from "./tips_text.js";

/** Why the open model cannot be changed: a job is changing it, or a result waits. */
export function heldReason() {
	if (state.model === null) {
		return OFF.no_model;
	}
	const job = modelJob();
	if (job) {
		return job.kind === "ai" ? OFF.ai_working : OFF.edit_working;
	}
	if (isApplying()) {
		return OFF.edit_working;
	}
	return state.pending ? OFF.result_waits(state.pending.version) : null;
}

/** The check of the setup that says something is not there, or undefined. Nothing is known before they were read. */
function findMissing(id) {
	return state.setup?.checks.find((check) => check.id === id && check.state !== "ok");
}

/** Why there is no AI to work on notes, or null. */
function missingAi() {
	const check = findMissing("ai");
	if (check) {
		// For a chosen one that cannot work, such as one not signed in, the server says what to do.
		return check.fix.kind === "text" ? check.fix.text : OFF.no_ai;
	}
	return findMissing("ai_folder")?.detail ?? null;
}

/** Why the AI cannot work on a note. */
export function aiReason() {
	return heldReason() ?? (findMissing("blender") ? OFF.no_blender : null) ?? missingAi();
}

/** Why there is no clip to play. */
export function clipReason() {
	if (state.model === null) {
		return OFF.no_model;
	}
	if (state.clips.length === 0) {
		return OFF.no_clips;
	}
	return state.clipName === null ? OFF.no_clip : null;
}

/**
 * Why the selected clip cannot be edited by hand. `control` is the name of the control that asks, and `needsBlender` whether
 * Blender makes its edit.
 */
export function editReason(control, needsBlender = true) {
	const reason = clipReason() ?? heldReason();
	if (reason) {
		return reason;
	}
	if (state.version !== state.model.current) {
		return OFF.other_version(control, state.version, state.model.current);
	}
	return (ownClip() ? null : OFF.clip_missing) ?? (needsBlender && findMissing("blender") ? OFF.no_blender : null);
}

/** Why a fault cannot be fixed now. A change of the events alone is made without Blender. */
export function fixReason(fault) {
	return editReason("Fix", fault.fix !== "events")
		?? (activePose() ? OFF.pose_waits : null)
		?? (activeRetime() ? OFF.retime_waits : null);
}

/** Why a switch of the view cannot be used. */
export function switchReason(name) {
	return name === "faultView" && pickedFault() === null ? OFF.no_fault : null;
}

/** Why the clip cannot be retimed. */
export function retimeReason() {
	return editReason(TIPS.retime.name) ?? (activePose() ? OFF.pose_waits : null);
}

/**
 * Why these parts cannot be posed. A clip that moves only some bones takes no others; of the parts only the top ones
 * count, because the rest are carried along and not changed themselves.
 */
export function poseReason(parts = state.parts) {
	const reason = editReason(TIPS.pose.name) ?? (activeRetime() ? OFF.retime_waits : null);
	if (reason) {
		return reason;
	}
	if (parts.length === 0) {
		return OFF.no_part;
	}
	if (state.rig === null) {
		return OFF.loading;
	}
	const known = new Set(state.rig.bones.map((bone) => bone.name));
	const unknown = parts.filter((part) => !known.has(part));
	if (unknown.length > 0) {
		// While comparing, a click on the other version's model can select these.
		return OFF.not_in_version(unknown, state.version);
	}
	const {kind, name} = ownClip();
	if (!KIND_WORDS[kind]) {
		return null;
	}
	const belonging = kindBones(kind);
	const outside = topParts(parts).filter((part) => !belonging.has(part) && !state.rig.keyed[name]?.includes(part));
	return outside.length === 0 ? null : OFF.outside_kind(name, KIND_WORDS[kind], outside);
}

/** Why a prop cannot be placed by hand: the version in view does not have its bone. */
export function placeReason(prop) {
	if (!state.rig) {
		return OFF.loading;
	}
	return state.rig.bones.some(({name}) => name === prop.bone) ? null : OFF.prop_without_bone(prop.bone, state.version);
}

/** Why the parts below these cannot be selected with them. */
export function belowReason(parts = state.parts) {
	if (parts.length === 0) {
		return OFF.no_part;
	}
	return withPartsBelow(parts).length === parts.length ? OFF.none_below : null;
}

/** Why the parts above these cannot be selected. */
export function aboveReason(parts = state.parts) {
	if (parts.length === 0) {
		return OFF.no_part;
	}
	return partsAbove(parts).length === 0 ? OFF.none_above : null;
}

/** Why the last step cannot be undone, or with `isRedo` brought again. A change that is being applied is held. */
export function historyReason(isRedo = false) {
	const step = nextStep(isRedo);
	if (!step) {
		return isRedo ? OFF.nothing_undone : OFF.nothing_done;
	}
	return "pose" in step.after || "retime" in step.after ? heldReason() : null;
}

/** Why the checks cannot run. A model without a checker config is checked with general limits. */
export function checkReason() {
	return state.model === null ? OFF.no_model : null;
}

/** Why the file the model came from cannot be looked at again. */
export function refreshReason() {
	const reason = heldReason();
	if (reason) {
		return reason;
	}
	const source = state.model.source.glb ?? "";
	return source.toLowerCase().endsWith(".glb") ? null : OFF.imported(source.split(/[\\/]/).at(-1));
}

/** The job of a kind that is waiting or running for the open model, or undefined. */
export function jobOf(kind) {
	return state.jobs.find((job) => job.kind === kind && job.model === state.model?.id && isActive(job));
}

/** Why the balance of the clip cannot be measured. */
export function measureReason() {
	return clipReason() ?? (ownClip() ? null : OFF.clip_missing) ?? (jobOf("physics") ? OFF.measuring : null);
}

/** Why the model cannot be audited. */
export function auditReason() {
	if (state.model === null) {
		return OFF.no_model;
	}
	return (findMissing("blender") ? OFF.no_blender : null) ?? (jobOf("audit") ? OFF.measuring : null);
}

/** Why a version cannot be sent to the game. */
export function sendGameReason() {
	if (state.model === null) {
		return OFF.no_model;
	}
	if (!state.model.game?.glb_to) {
		return OFF.no_game_target;
	}
	const isBusy = state.jobs.some((job) => job.model === state.model.id && isActive(job));
	return heldReason() ?? (isBusy ? OFF.job_running : null);
}

/** Why nothing can be compared. */
export function compareReason() {
	if (state.model === null) {
		return OFF.no_model;
	}
	return otherVersions(state.model, state.version).length === 0 ? OFF.one_version : null;
}

/** Why the version in view cannot be made the current one. */
export function makeCurrentReason() {
	if (state.model !== null && isPending(versionEntry(state.version))) {
		return OFF.is_pending;
	}
	return heldReason() ?? (state.version === state.model.current ? OFF.is_current : null);
}
