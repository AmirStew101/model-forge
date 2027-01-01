// The list of props with how each is shown and the way to place it. It is in the Info tab.

import {el, setOff, setPressed, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {propMenu} from "./menus.js";
import {placeReason} from "./off.js";
import {startPlacing, stopPlacing} from "./place.js";
import {PROP_MODES, propMode, setPropModes} from "./props.js";
import {afterPress} from "./redraw.js";
import {showSettings} from "./settings_dialog.js";
import {state, watch} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Build the picker of how a prop is shown. */
export function buildShowPicker(prop) {
	const picker = el("select", {"aria-label": `Show ${prop.name}`, dataset: tip("prop")});
	picker.append(...PROP_MODES.map((value) => el("option", {value, textContent: TIPS[`prop_${value}`].name})));
	picker.value = propMode(prop);
	picker.onchange = () => setPropModes([prop], picker.value);
	return picker;
}

/** Build the row of one prop. Returns the element and `draw`, which shows how things are now. */
function buildProp(prop) {
	/** The prop as it is now: another place on its bone makes another object of it. */
	const current = () => state.props.find(({id}) => id === prop.id) ?? prop;
	const picker = buildShowPicker(prop);
	const place = el("button", {textContent: TIPS.prop_place.name, dataset: tip("prop_place")});
	const isPlaced = () => state.placing?.id === prop.id;
	place.onclick = () => (isPlaced() ? stopPlacing() : startPlacing(current()));
	const root = el("div", {className: "prop"}, el("span", {textContent: prop.name}), picker, place);
	setMenu(root, () => propMenu(current()));

	/** Show how the prop is shown, and whether it is being placed. */
	function draw() {
		picker.value = propMode(prop);
		setPressed(place, isPlaced());
		setOff(place, placeReason(current()));
	}
	draw();
	return {root, draw};
}

/** Build the list of props. Returns the element. */
export function buildProps() {
	const root = el("section");
	let rows = [];
	/** What the rows were built for. Where a prop sits changes with every move of a drag, and is not in them. */
	let built = null;

	/** Build the list again when other props are there. */
	function build() {
		const now = JSON.stringify([state.propsProblem, state.props.map(({id, name, bone}) => [id, name, bone])]);
		if (now === built) {
			return;
		}
		built = now;
		const all = PROP_MODES.map((mode) => {
			const name = `props_${mode}`;
			const button = el("button", {textContent: TIPS[name].name, dataset: tip(name)});
			button.onclick = () => setPropModes(state.props, mode);
			return button;
		});
		const add = el("button", {textContent: TIPS.props_manage.name, dataset: tip("props_manage"), onclick: () => showSettings("props")});
		rows = state.props.map(buildProp);
		root.replaceChildren(el("h2", {textContent: "Props"}), ...rows.map((row) => row.root));
		if (state.propsProblem) {
			root.append(el("p", {className: "problem", textContent: state.propsProblem}));
		}
		root.append(el("div", {className: "prop-buttons"}, ...(state.props.length > 0 ? all : []), add));
	}

	watch(["props", "propsProblem"], () => afterPress(build));
	watch(["propModes", "placing", "rig"], () => rows.forEach((row) => row.draw()));
	return root;
}
