// What the user does with a fault of the clip in view: picks it, ignores it, or lists it again.

import * as api from "./api.js";
import {isStepOpen} from "./history.js";
import {timeOfClipFrame} from "./player.js";
import {lastFrame, pickedFault, setState, state, toClockFrame, watch} from "./state.js";

/** The whole frames a fault is on, as the clock shows them, or null for a fault without frames. */
function framesOf(fault) {
	if (fault.frames === null) {
		return null;
	}
	const [first, last] = fault.frames.map(toClockFrame);
	return [Math.max(0, Math.floor(first)), Math.min(lastFrame(), Math.ceil(last))];
}

/**
 * Pick a fault: select its parts, mark its frames, and stop on the one where it is worst, with the fault view on. During a
 * drag nothing happens, because the drag works on what was selected when it began.
 */
export function pickFault(fault) {
	if (isStepOpen()) {
		return;
	}
	const range = framesOf(fault);
	const frame = fault.frame ?? fault.frames?.[0] ?? null;
	setState({
		playing: false,
		faultId: fault.id,
		faultView: true,
		parts: [...fault.parts ?? []],
		tintMesh: null,
		range: range && range[0] <= range[1] ? range : null,
		wholeClip: false,
		time: frame === null ? state.time : timeOfClipFrame(frame),
	});
}

/** Let go of the picked fault. What it selected stays selected. */
export function unpickFault() {
	setState({faultId: null, faultView: false});
}

/** Move a fault of the clip in view to the ignored ones, or with `ignored` false back to the others. */
export async function setIgnored(fault, ignored) {
	const {model, version, clipName} = state;
	const faults = await (ignored ? api.ignoreFault : api.unignoreFault)(model.id, version, clipName, fault.id);
	if (state.model?.id !== model.id || state.version !== version) {
		return;
	}
	setState({faults});
	if (ignored && state.faultId === fault.id) {
		// Its card is out of sight now, so nothing would say what the view goes on showing.
		unpickFault();
	}
}

/** Let go of a picked fault when its clip is left, or when a check no longer finds it. */
export function followFaults() {
	watch(["clipName", "version", "model"], () => {
		if (state.faultId !== null) {
			unpickFault();
		}
	});
	watch(["faults"], () => {
		if (state.faultId !== null && state.faults !== null && pickedFault() === null) {
			unpickFault();
		}
	});
}
