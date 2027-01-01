// The change made by hand that waits to be applied, a new timing or a pose, for the buttons and the menus alike.

import {applyPose, describePose, discardPose} from "./pose.js";
import {applyRetime, describeRetime, discardRetime} from "./retime.js";
import {activePose, activeRetime, guarded, isHeld, setState, state} from "./state.js";

/** The two edits made by hand: what is waiting to be applied, how to say it, apply it and drop it. */
const EDITS = [
	{active: activeRetime, describe: describeRetime, apply: applyRetime, discard: discardRetime},
	{active: activePose, describe: describePose, apply: applyPose, discard: discardPose},
];

/** The edit that waits to be applied, or undefined. There is never more than one. */
export function waitingEdit() {
	return EDITS.find((edit) => edit.active());
}

/** Apply the edit that waits. It is held from the press until its result is there, so what is applied is what is seen. */
export async function applyEdit() {
	if (isHeld()) {
		return;
	}
	const {apply} = waitingEdit();
	setState({message: null, applying: state.model.id});
	await guarded(apply);
	setState({applying: null});
}
