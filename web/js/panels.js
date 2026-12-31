// The right side: one tab at a time.

import {el, tip} from "./dom.js";
import {balanceOf} from "./balance.js";
import {buildBalance} from "./panel_balance.js";
import {buildChanges} from "./panel_changes.js";
import {buildFaults} from "./panel_faults.js";
import {buildInfo} from "./panel_info.js";
import {buildModelTab} from "./panel_model.js";
import {buildNotes} from "./panel_notes.js";
import {buildResult} from "./panel_result.js";
import {clipFaults, clipNotes, isUnfinished, movedClips, setState, state, watch} from "./state.js";

/** The tabs in order. `name` is the tab's in the state; `count` gives the number beside the label, 0 for none. */
const TABS = [
	{name: "result", label: "Result", build: buildResult, count: () => 0},
	{name: "notes", label: "Notes", build: buildNotes, count: () => clipNotes().filter(isUnfinished).length},
	{name: "faults", label: "Faults", build: buildFaults, count: () => clipFaults().length},
	{name: "balance", label: "Balance", build: buildBalance, count: () => balanceOf(state.version)?.findings?.length ?? 0},
	{name: "changes", label: "Changes", build: buildChanges, count: () => movedClips().length},
	{name: "model", label: "Model", build: buildModelTab, count: () => clipNotes(null).filter(isUnfinished).length},
	{name: "info", label: "Info", build: buildInfo, count: () => 0},
];

/** Build the tabs and their panels. Every panel keeps itself up to date; the tab only decides which one shows. */
export function buildPanels(root) {
	const tabList = el("div", {className: "tabs", role: "tablist"});
	const entries = TABS.map((tab) => {
		const button = el("button", {role: "tab", dataset: tip(`tab_${tab.name}`)});
		const panel = el("div", {className: "panel", role: "tabpanel", "aria-label": tab.label});
		button.onclick = () => setState({tab: tab.name});
		tab.build(panel);
		return {tab, button, panel};
	});

	/** Show the open tab's panel and hide the others. The Result tab is only there while a result waits. */
	function drawTabs() {
		for (const {tab, button, panel} of entries) {
			button.hidden = tab.name === "result" && state.pending === null;
			button.setAttribute("aria-selected", String(tab.name === state.tab));
			panel.hidden = tab.name !== state.tab;
		}
	}

	/** Open the Result tab when a result arrives, and go to Notes when it is gone. */
	function followResult() {
		if (state.pending !== null) {
			setState({tab: "result"});
		}
		else if (state.tab === "result") {
			setState({tab: "notes"});
		}
		drawTabs();
	}

	/** Write the tab labels with their counts. */
	function drawLabels() {
		for (const {tab, button} of entries) {
			const count = tab.count();
			button.textContent = count > 0 ? `${tab.label} ${count}` : tab.label;
		}
	}

	tabList.append(...entries.map(({button}) => button));
	root.append(tabList, ...entries.map(({panel}) => panel));
	drawLabels();
	drawTabs();
	watch(["pending"], followResult);
	watch(["tab"], drawTabs);
	watch(["clipName", "notes", "faults", "comparison", "physics"], drawLabels);
}
