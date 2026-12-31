// The View tab of Settings: how the 3D view and the page look.

import {buildNumber, buildSetting, buildSlider, buildSwitch} from "./controls.js";
import {el, tip} from "./dom.js";
import {resetPanels} from "./layout.js";
import {backgroundColor} from "./look.js";
import {setPage, state} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Bounds of a player distance, in meters. */
export const DISTANCE = {min: 0.5, max: 20, step: 0.1, unit: "m", hasSlider: true};

/** Build the row of one of the page's own settings. */
function buildPageSetting(tipName, name, control) {
	return buildSetting(tipName, control, state.page[name], (value) => {
		setPage({[name]: value});
	});
}

/** Write a delay. */
const describeDelay = (seconds) => (seconds === 0 ? "At once" : `${seconds} s`);

/** Show a shade as a patch of the color it gives. */
function buildSwatch(shade) {
	return el("span", {className: "swatch", style: {background: backgroundColor(shade)}});
}

/** Build the View tab. */
export function buildView(root) {
	const shade = buildSlider({min: 0, max: 90, step: 1, describe: buildSwatch, live: (value) => setPage({shade: value})});
	const reset = el("button", {textContent: "Reset", dataset: tip("reset_panels"), onclick: resetPanels});
	const name = el("span", {className: "setting-name", textContent: TIPS.reset_panels.name});
	root.append(
		buildPageSetting("set_eye_height", "eyeHeight", buildNumber({min: 0.2, max: 5, step: 0.05, unit: "m"})),
		buildPageSetting("set_default_distance", "playerDistance", buildNumber(DISTANCE)),
		buildPageSetting("set_grid", "grid", buildSwitch(TIPS.set_grid.name)),
		buildPageSetting("set_shade", "shade", shade),
		buildPageSetting("set_hover_delay", "hoverDelay", buildSlider({min: 0, max: 3, step: 0.1, describe: describeDelay})),
		el("div", {className: "setting", dataset: tip("reset_panels")}, name, el("span", {}, reset)),
	);
}
