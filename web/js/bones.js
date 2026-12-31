// The dropdown of the open model's bones.

import {buildSearchSelect} from "./search_select.js";
import {state} from "./state.js";
import {OFF} from "./tips_text.js";

/** Bones that are a hand and not one of its fingers. */
const HAND = /^(hand|wrist)\b|[._ ]hand\b|hand[._ ](l|r|left|right)$/i;

/** Build the dropdown, with the hands first because most things are held. */
export function buildBoneSelect() {
	const names = (state.rig?.bones ?? []).map((bone) => bone.name);
	const hands = names.filter((name) => HAND.test(name));
	const others = names.filter((name) => !hands.includes(name));
	const groups = [{title: "Hands", names: hands}, {title: "Other bones", names: others}];
	const control = buildSearchSelect(groups, "Choose a bone");
	if (names.length === 0) {
		control.setOff(OFF.no_bones);
	}
	return control;
}
