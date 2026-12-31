// The left side: the clips, or the parts of the model.

import {buildClips} from "./clips.js";
import {el, tip} from "./dom.js";
import {buildParts} from "./panel_parts.js";
import {setState, state, watch} from "./state.js";

/** The tabs: name in the state, label and what builds each. */
const TABS = [["clips", "Clips", buildClips], ["parts", "Parts", buildParts]];

/** Build the left side. */
export function buildLeftPanel(root) {
	const entries = TABS.map(([name, label, build]) => {
		const button = el("button", {role: "tab", textContent: label, dataset: tip(`tab_${name}`)});
		const panel = el("div", {className: "left-tab", role: "tabpanel", "aria-label": label});
		button.onclick = () => setState({leftTab: name});
		build(panel);
		return {name, button, panel};
	});

	/** Show the open tab. */
	function drawTabs() {
		for (const {name, button, panel} of entries) {
			button.setAttribute("aria-selected", String(name === state.leftTab));
			panel.hidden = name !== state.leftTab;
		}
	}

	root.append(el("div", {className: "tabs", role: "tablist"}, ...entries.map(({button}) => button)));
	root.append(...entries.map(({panel}) => panel));
	watch(["leftTab"], drawTabs);
	drawTabs();
}
