// The list of props with how each is shown. It is in the Info tab.

import {el, tip} from "./dom.js";
import {PROP_MODES, propMode, setPropModes} from "./props.js";
import {showSettings} from "./settings_dialog.js";
import {state, watch} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Build the picker of one prop. */
function buildProp(prop) {
	const picker = el("select", {"aria-label": prop.name});
	picker.append(...PROP_MODES.map((value) => el("option", {value, textContent: TIPS[`prop_${value}`].name})));
	picker.value = propMode(prop);
	picker.onchange = () => setPropModes([prop], picker.value);
	return el("label", {className: "prop", dataset: tip("prop")}, el("span", {textContent: prop.name}), picker);
}

/** Build the list of props. Returns the element. */
export function buildProps() {
	const root = el("section");
	watch(["props", "propModes", "propsProblem"], () => {
		const all = PROP_MODES.map((mode) => {
			const name = `props_${mode}`;
			const button = el("button", {textContent: TIPS[name].name, dataset: tip(name)});
			button.onclick = () => setPropModes(state.props, mode);
			return button;
		});
		const add = el("button", {textContent: TIPS.props_manage.name, dataset: tip("props_manage"), onclick: () => showSettings("props")});
		root.replaceChildren(el("h2", {textContent: "Props"}), ...state.props.map(buildProp));
		if (state.propsProblem) {
			root.append(el("p", {className: "problem", textContent: state.propsProblem}));
		}
		root.append(el("div", {className: "prop-buttons"}, ...(state.props.length > 0 ? all : []), add));
	});
	return root;
}
