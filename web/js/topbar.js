// The top bar: model and version pickers, new-file check, checks, compare and the windows. Running jobs and the message line
// are over the 3D view, because they come and go by themselves and would push the page from under the pointer.

import {
	checkClips,
	checkForNewFile,
	isPending,
	makeCurrent,
	openModel,
	openVersion,
	otherVersions,
	setCompare,
} from "./actions.js";
import {showAddModel, showAddVersion} from "./dialogs.js";
import {el, formatDate, jobTime, setOff, setPressed, tip, versionName} from "./dom.js";
import {askToSend} from "./game.js";
import {showHelp} from "./help_dialog.js";
import {setMenu} from "./menu.js";
import {versionMenu} from "./menus.js";
import {checkReason, compareReason, heldReason, makeCurrentReason, refreshReason, sendGameReason} from "./off.js";
import {showSettings} from "./settings_dialog.js";
import {neededCount} from "./setup.js";
import {showSetup} from "./setup_panel.js";
import {guarded, isActive, setState, state, versionEntry, watch} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";
import {refresh as refreshPage} from "./update.js";

/** Value of the model picker's entry that opens the add-model form. */
const ADD_MODEL = "\u0000add";

/** Name of a version in the pickers, such as "v2 · current · Jan 5, 2026, 10:30 AM". */
function versionTitle(version, model) {
	const mark = version.n === model.current ? "current" : "";
	return [versionName(version), mark, formatDate(version.created)].filter(Boolean).join(" · ");
}

/** Fill a picker with [value, text, disabled?] entries and select one. */
function fillPicker(picker, options, selected) {
	picker.replaceChildren(...options.map(([value, textContent, disabled = false]) => (
		el("option", {value, textContent, disabled})
	)));
	picker.value = String(selected);
}

/** Build the top bar and keep it up to date. */
export function buildTopbar(root) {
	const modelPicker = el("select", {"aria-label": "Model", className: "model-picker", dataset: tip("model")});
	const versionPicker = el("select", {"aria-label": "Version", className: "version-picker", dataset: tip("version")});
	// Shown beside the picker while another version than the current one is looked at.
	const currentButton = el("button", {textContent: TIPS.menu_make_current.name, hidden: true, dataset: tip("menu_make_current")});
	const addButton = el("button", {textContent: "Add version…", dataset: tip("add_version"), onclick: showAddVersion});
	const refreshButton = el("button", {textContent: "Check for new file", dataset: tip("check_file")});
	const checkButton = el("button", {textContent: "Run checks", dataset: tip("run_checks")});
	const propsButton = el("button", {textContent: TIPS.props_open.name, dataset: tip("props_open")});
	const sendButton = el("button", {textContent: "Send to game…", dataset: tip("send_game")});
	const compareButton = el("button", {textContent: "Compare", dataset: tip("compare")});
	const otherPicker = el("select", {
		"aria-label": "Compare with",
		className: "version-picker",
		hidden: true,
		dataset: tip("compare_with"),
	});
	const message = el("div", {className: "message", role: "status"});
	const jobs = el("div", {className: "jobs"});
	const refresh = el("button", {
		className: "icon",
		textContent: "↻",
		"aria-label": "Refresh",
		dataset: tip("refresh_page"),
	});
	const settings = el("button", {
		className: "icon",
		textContent: "⚙",
		"aria-label": "Settings",
		dataset: tip("settings"),
	});
	const help = el("button", {className: "icon", textContent: "?", "aria-label": "Help", dataset: tip("help")});
	// Shown while something the app needs is missing, so the Setup panel need not open again and again.
	const setupMark = el("button", {className: "setup-mark", hidden: true, dataset: tip("setup_mark")});

	/** Buttons whose action is still running. */
	const running = new Set();

	/** Turn the buttons on that can be used now. While the model is held no other version may be added. */
	function drawButtons() {
		const busy = (button) => (running.has(button) ? OFF.busy : null);
		setOff(addButton, heldReason());
		setOff(refreshButton, refreshReason() ?? busy(refreshButton));
		setOff(checkButton, checkReason() ?? busy(checkButton));
		setOff(sendButton, sendGameReason() ?? busy(sendButton));
		setOff(compareButton, compareReason());
		setOff(propsButton, state.model === null ? OFF.no_model : null);
		// A version can be gone from the model a moment before another one is shown.
		const entry = state.model && versionEntry(state.version);
		// A result that waits is decided on in its own bar.
		currentButton.hidden = !entry || entry.n === state.model.current || isPending(entry);
		setOff(currentButton, currentButton.hidden ? null : makeCurrentReason() ?? busy(currentButton));
	}

	/** Run a server action with its button off, so it cannot be started twice. */
	async function runFrom(button, action) {
		running.add(button);
		drawButtons();
		setState({message: null});
		await guarded(action);
		running.delete(button);
		drawButtons();
	}

	modelPicker.onchange = () => {
		if (modelPicker.value === ADD_MODEL) {
			modelPicker.value = state.model?.id ?? "";
			showAddModel();
			return;
		}
		guarded(() => openModel(modelPicker.value));
	};
	versionPicker.onchange = () => guarded(() => openVersion(Number(versionPicker.value)));
	otherPicker.onchange = () => guarded(() => setCompare(Number(otherPicker.value)));
	refreshButton.onclick = () => runFrom(refreshButton, checkForNewFile);
	checkButton.onclick = () => runFrom(checkButton, () => checkClips());
	currentButton.onclick = () => runFrom(currentButton, makeCurrent);
	propsButton.onclick = () => showSettings("props");
	sendButton.onclick = () => runFrom(sendButton, () => askToSend());
	refresh.onclick = () => refreshPage();
	settings.onclick = () => showSettings();
	help.onclick = showHelp;
	setupMark.onclick = () => showSetup();
	setMenu(versionPicker, versionMenu);
	setMenu(otherPicker, versionMenu);
	compareButton.onclick = () => guarded(() => setCompare(state.compare ? null : state.otherVersion));

	root.append(
		el("h1", {textContent: "Model Forge"}),
		modelPicker,
		versionPicker,
		currentButton,
		addButton,
		compareButton,
		otherPicker,
		refreshButton,
		checkButton,
		propsButton,
		sendButton,
		setupMark,
		el("div", {className: "topbar-icons"}, refresh, settings, help),
	);
	document.getElementById("viewport").append(el("div", {className: "view-top"}, jobs, message));
	drawButtons();

	watch(["models", "model"], () => {
		const options = (state.models ?? []).map((model) => [model.id, model.name]);
		const none = state.models?.length === 0 ? [["", "No model"]] : [];
		fillPicker(modelPicker, [...none, ...options, [ADD_MODEL, "Add model…"]], state.model?.id ?? "");
		versionPicker.hidden = state.model === null;
	});
	watch(["model", "jobs", "pending", "applying"], drawButtons);
	watch(["model", "version", "compare", "otherVersion"], () => {
		const {model, version} = state;
		const titles = new Map(model.versions.map((entry) => [entry.n, versionTitle(entry, model)]));
		const others = otherVersions(model, version);
		const newestFirst = [...model.versions].sort((first, second) => second.n - first.n);
		// A waiting result is opened from its bar; it is no version to work from until it is accepted.
		fillPicker(versionPicker, newestFirst.map((entry) => [entry.n, titles.get(entry.n), isPending(entry)]), version);
		fillPicker(otherPicker, others.map((number) => [number, titles.get(number)]), state.otherVersion);
		otherPicker.hidden = !state.compare;
		drawButtons();
		setPressed(compareButton, state.compare);
	});
	watch(["setup"], () => {
		const needed = neededCount();
		setupMark.hidden = needed === 0;
		setupMark.textContent = needed === 1 ? "Setup: 1 thing needed" : `Setup: ${needed} things needed`;
	});
	watch(["message"], () => drawMessage(message));
	watch(["jobs"], () => drawJobs(jobs));
	drawMessage(message);
	drawJobs(jobs);
}

/** Write the message line, with a button that clears it. */
function drawMessage(root) {
	root.replaceChildren();
	root.classList.toggle("error", state.message?.error ?? false);
	root.hidden = state.message === null;
	if (state.message) {
		const close = el("button", {
			className: "quiet",
			textContent: "×",
			"aria-label": "Dismiss",
			dataset: tip("dismiss"),
		});
		close.onclick = () => setState({message: null});
		root.append(el("span", {textContent: state.message.text, dataset: tip("message")}), close);
	}
}

/** Show the running job and how many wait behind it; nothing while none is active. */
function drawJobs(root) {
	const active = state.jobs.filter(isActive);
	root.replaceChildren();
	root.hidden = active.length === 0;
	if (active.length === 0) {
		return;
	}

	const job = active[0];
	const waiting = active.length > 1 ? ` +${active.length - 1}` : "";
	root.append(el("span", {textContent: job.title + waiting}));
	if (typeof job.progress === "number") {
		root.append(el("progress", {"aria-label": "Progress", value: job.progress}));
	}
	else if (job.status === "running") {
		// Drawn again with every poll, which is often enough for a clock in seconds.
		root.append(el("time", {textContent: jobTime(job)}));
	}
	Object.assign(root.dataset, tip("jobs", active.map((entry) => entry.title).join("\n")));
}
