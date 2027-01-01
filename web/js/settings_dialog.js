// The Settings window: a tab for each group of settings, down its left side.

import {getSettings} from "./api.js";
import {buildVersionLine} from "./app_version.js";
import {buildDialogHead, openDialog, setDialogModel} from "./dialogs.js";
import {el, isOff, setOff, tip} from "./dom.js";
import {buildAi, buildPrograms} from "./settings_app.js";
import {buildGame} from "./settings_game.js";
import {buildModel} from "./settings_model.js";
import {buildProps} from "./settings_props.js";
import {buildView} from "./settings_view.js";
import {showSetup} from "./setup_panel.js";
import {guarded, setPage, state} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/**
 * The tabs in order. `build` gets the tab's page, the server's settings, and the head, where a button can go. Those of
 * the model are off while none is open.
 */
const TABS = [
	{name: "programs", label: "Programs", build: buildPrograms},
	{name: "ai", label: "AI", build: buildAi},
	{name: "view", label: "View", build: buildView},
	{name: "model", label: "Model", ofModel: true, build: buildModel},
	{name: "props", label: "Props", ofModel: true, build: buildProps},
	{name: "game", label: "Send to game", ofModel: true, build: buildGame},
];

/** Open Settings on a tab, or on the one used last. */
export async function showSettings(name = state.page.settingsTab) {
	const answer = await guarded(getSettings);
	if (!answer) {
		return;
	}
	/** The server's settings, which the tabs keep up to date as they change them. */
	const settings = {...answer};
	const page = el("div", {className: "dialog-body", role: "tabpanel"});
	const buttons = TABS.map((tab) => {
		const button = el("button", {className: "row", role: "tab", textContent: tab.label, dataset: tip(`settings_${tab.name}`)});
		setOff(button, tab.ofModel && !state.model ? OFF.no_model : null);
		button.onclick = () => show(tab);
		return button;
	});

	/** Show a tab. */
	function show(tab) {
		setPage({settingsTab: tab.name});
		setDialogModel(tab.ofModel ? state.model.id : null);
		const title = el("h3", {textContent: tab.label});
		if (tab.ofModel) {
			title.append(el("span", {className: "dim", textContent: ` ${state.model.name}`}));
		}
		const head = el("div", {className: "tab-head"}, title);
		const content = el("div");
		page.replaceChildren(head, content);
		page.scrollTop = 0;
		tab.build(content, settings, head);
		buttons.forEach((button, index) => button.setAttribute("aria-selected", String(TABS[index] === tab)));
	}

	const setup = el("button", {className: "setup-link", textContent: TIPS.setup_open.name, dataset: tip("setup_open")});
	setup.onclick = () => showSetup();

	const own = TABS.flatMap((tab, index) => (tab.ofModel ? [buttons[index]] : []));
	const app = buttons.filter((button) => !own.includes(button));
	const list = el(
		"nav",
		{role: "tablist", "aria-label": "Settings"},
		el("p", {className: "dim", textContent: "The app"}),
		...app,
		el("p", {className: "dim", textContent: state.model?.name ?? "The model"}),
		...own,
		setup,
		buildVersionLine(),
	);
	openDialog(el("div", {className: "window settings"}, buildDialogHead("Settings"), el("div", {className: "columns"}, list, page)));
	const index = Math.max(0, TABS.findIndex((tab) => tab.name === name));
	show(isOff(buttons[index]) ? TABS[0] : TABS[index]);
}
