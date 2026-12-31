// Why a control cannot be used right now, as the sentence its description shows. Null means it can be used.

import {isPending, otherVersions} from "./actions.js";
import {kindBones} from "./parts.js";
import {activePose, activeRetime, isActive, modelJob, ownClip, state, versionEntry} from "./state.js";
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

/** Why the selected clip cannot be edited by hand. `control` is the name of the control that asks. */
export function editReason(control) {
	const reason = clipReason() ?? heldReason();
	if (reason) {
		return reason;
	}
	if (state.version !== state.model.current) {
		return OFF.other_version(control, state.version, state.model.current);
	}
	return (ownClip() ? null : OFF.clip_missing) ?? (findMissing("blender") ? OFF.no_blender : null);
}

/** Why the clip cannot be retimed. */
export function retimeReason() {
	return editReason(TIPS.retime.name) ?? (activePose() ? OFF.pose_waits : null);
}

/** Why the selected parts cannot be posed. A clip that moves only some bones takes no others. */
export function poseReason() {
	const reason = editReason(TIPS.pose.name) ?? (activeRetime() ? OFF.retime_waits : null);
	if (reason) {
		return reason;
	}
	if (state.parts.length === 0) {
		return OFF.no_part;
	}
	if (state.rig === null) {
		return OFF.loading;
	}
	const {kind, name} = ownClip();
	if (!KIND_WORDS[kind]) {
		return null;
	}
	const belonging = kindBones(kind);
	const outside = state.parts.filter((part) => !belonging.has(part) && !state.rig.keyed[name]?.includes(part));
	return outside.length === 0 ? null : OFF.outside_kind(name, KIND_WORDS[kind], outside);
}

/** Why the checks cannot run. */
export function checkReason() {
	if (state.model === null) {
		return OFF.no_model;
	}
	return state.model.source.checker_config ? null : OFF.no_checker;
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
