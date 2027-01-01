// The View tab of Settings: how the 3D view, the page and its window look.

import {putSettings} from "./api.js";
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

/** The server's name of the switch that opens the window filling the screen. */
const MAXIMIZED = "open_maximized";

/** Build the switch of how the window opens. The server keeps it, because it opens the window; an older one has none. */
function buildMaximized(settings) {
	if (!(MAXIMIZED in settings)) {
		return null;
	}
	const control = buildSwitch(TIPS.set_open_maximized.name);
	return buildSetting("set_open_maximized", control, settings[MAXIMIZED], async (value) => {
		Object.assign(settings, await putSettings({[MAXIMIZED]: value}));
		return settings[MAXIMIZED];
	});
}

/** Write a delay. */
const describeDelay = (seconds) => (seconds === 0 ? "At once" : `${seconds} s`);

/** Show a shade as a patch of the color it gives. */
function buildSwatch(shade) {
	return el("span", {className: "swatch", style: {background: backgroundColor(shade)}});
}

/** Build the View tab. */
export function buildView(root, settings) {
	const shade = buildSlider({min: 0, max: 90, step: 1, describe: buildSwatch, live: (value) => setPage({shade: value})});
	const reset = el("button", {textContent: "Reset", dataset: tip("reset_panels"), onclick: resetPanels});
	const name = el("span", {className: "setting-name", textContent: TIPS.reset_panels.name});
	root.append(
		buildPageSetting("set_eye_height", "eyeHeight", buildNumber({min: 0.2, max: 5, step: 0.05, unit: "m"})),
		buildPageSetting("set_default_distance", "playerDistance", buildNumber(DISTANCE)),
		buildPageSetting("set_grid", "grid", buildSwitch(TIPS.set_grid.name)),
		buildPageSetting("set_shade", "shade", shade),
		buildPageSetting("set_hover_delay", "hoverDelay", buildSlider({min: 0, max: 3, step: 0.1, describe: describeDelay})),
		...[buildMaximized(settings)].filter(Boolean),
		el("div", {className: "setting", dataset: tip("reset_panels")}, name, el("span", {}, reset)),
	);
}
