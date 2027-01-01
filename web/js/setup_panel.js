// The Setup panel: what the app needs, each with the control that puts it right, and the way to a first model.

import {buildAiChoice} from "./ai_choice.js";
import {dismissSetup, getSettings, makeShortcut, putSettings} from "./api.js";
import {buildSetting} from "./controls.js";
import {buildDialogHead, closeDialog, openDialog, showAddModel} from "./dialogs.js";
import {el, setOff, tip} from "./dom.js";
import {buildFileRow} from "./file_row.js";
import {afterPress} from "./redraw.js";
import {isUsual, pathChoice} from "./settings_paths.js";
import {loadSetup, openSample} from "./setup.js";
import {guarded, state} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/** The word beside a check, by its state. */
const STATE_WORDS = {ok: "✓", missing: "Needed", optional: "Optional"};

/** Build a button named after its description. `run` may throw, and then `error` says why. */
function buildAction(name, className, error, run) {
	const button = el("button", {type: "button", className, textContent: TIPS[name].name, dataset: tip(name)});
	button.onclick = async () => {
		setOff(button, OFF.busy);
		error.textContent = "";
		try {
			await run();
		}
		catch (failure) {
			error.textContent = failure.message;
		}
		setOff(button, null);
	};
	return button;
}

/** Open the Setup panel. `known` is what was just read of the checks, which are read again without it. */
export async function showSetup(known = null) {
	if (!known) {
		// The checks start other programs, so the panel opens at once and fills when they are done.
		openDialog(el(
			"div",
			{className: "window setup"},
			buildDialogHead("Set up Model Forge"),
			el("div", {className: "dialog-body"}, el("p", {className: "setup-status", textContent: "Looking at what is there…"})),
		));
	}
	const waiting = document.querySelector(".setup");
	let problem = null;
	const answers = await Promise.all([known ?? loadSetup(), getSettings()]).catch((error) => {
		problem = error.message;
	});
	if (!known && !waiting.isConnected) {
		// It was closed meanwhile.
		return;
	}
	if (!answers) {
		// Opened by itself there is no panel yet, and nobody waits for one.
		if (!known) {
			waiting.querySelector(".setup-status").replaceWith(el("p", {className: "problem", textContent: problem}));
		}
		return;
	}
	/** The server's settings, so a path that was given but is wrong stays to be seen. */
	const [, settings] = answers;
	const status = el("p", {className: "setup-status", role: "status"});
	const needs = el("div", {className: "checks"});
	const extras = el("div", {className: "checks"});
	const first = el("section", {className: "card first-model"});
	const extrasHead = el("h3", {textContent: "Good to have"});
	const body = el("div", {className: "dialog-body"}, status, needs, first, extrasHead, extras);
	const done = el("button", {className: "primary", textContent: TIPS.setup_done.name, dataset: tip("setup_done")});
	const again = el("button", {textContent: TIPS.setup_again.name, dataset: tip("setup_again")});
	const foot = el("footer", {}, again, done);
	const panel = el("div", {className: "window setup"}, buildDialogHead("Set up Model Forge"), body, foot);

	/** Look at everything again and show what has changed. */
	async function refresh() {
		const [, values] = await Promise.all([loadSetup(), getSettings()]);
		Object.assign(settings, values);
		aiChoice?.refresh();
		// A path that was typed is kept by the press on the next button, which has to be there until the press is over.
		afterPress(draw);
	}

	/** The choice of the AI. It is built once, because it may be waiting for a step while the panel is drawn again. */
	const aiChoice = settings.providers ? buildAiChoice(settings, refresh, true) : null;

	/** Build the control that puts a check right, or null when only words help. */
	function buildFix({title, fix}, error) {
		const choice = fix.kind === "setting" ? pathChoice(fix.setting) : null;
		if (choice) {
			const given = settings[fix.setting];
			const isFound = () => (given ? settings.found?.[fix.setting] : undefined);
			const row = buildFileRow({...choice, isFound, empty: "path_default", isUsual: () => isUsual(settings, fix.setting)});
			return buildSetting(`set_${fix.setting}`, row, given, async (path) => {
				await putSettings({[fix.setting]: path});
				await refresh();
			});
		}
		if (fix.kind === "action" && fix.action === "shortcut") {
			return buildAction("setup_shortcut", "", error, async () => {
				await makeShortcut();
				await refresh();
			});
		}
		console.assert(fix.kind === "text", `No control is known for “${title}”.`);
		return null;
	}

	/** Build the head of a check: its state and its name. */
	function buildHead(check) {
		const mark = el("span", {className: `check-mark ${check.state}`, textContent: STATE_WORDS[check.state]});
		return el("div", {className: "check-head"}, mark, el("b", {textContent: check.title}));
	}

	/** Build the line of the AI, with its choice even when it is fine: a program that is ready can still have a step open. */
	function buildAiCheck(check) {
		return el(
			"div",
			{className: "check ai-check", dataset: tip(`check_${check.state}`)},
			buildHead(check),
			el("p", {className: "dim", textContent: check.detail}),
			check.fix && el("p", {textContent: check.fix.text}),
			// With none on this PC there is nothing to pick, and the words say what would do.
			settings.providers.some(({found}) => found) ? aiChoice.row : null,
		);
	}

	/** Build the line of one check. One that is fine stays short. */
	function buildCheck(check) {
		if (check.id === "ai" && aiChoice) {
			return buildAiCheck(check);
		}
		const error = el("p", {className: "form-error", role: "alert"});
		const isFine = check.state === "ok";
		const words = el("p", {className: "dim", textContent: check.detail});
		const more = [];
		if (!isFine && check.fix) {
			const isSaid = !check.fix.text || check.fix.text === check.detail;
			more.push(isSaid ? null : el("p", {textContent: check.fix.text}), buildFix(check, error), error);
		}
		const look = {className: `check ${check.state}`, dataset: tip(`check_${check.state}`)};
		return el("div", look, buildHead(check), words, ...more);
	}

	/** Say how things stand in one line. */
	function describe({ready, checks}) {
		const missing = checks.filter((check) => check.state === "missing").length;
		if (ready) {
			return "Everything the app needs is here.";
		}
		return missing === 1 ? "One thing is still needed." : `${missing} things are still needed.`;
	}

	/** Build the block that leads to a first model. */
	function drawFirst({sample}) {
		const error = el("p", {className: "form-error", role: "alert"});
		const hasModel = (state.models ?? []).length > 0;
		const hasSample = sample?.available ?? false;
		const open = buildAction("setup_sample", hasSample && !hasModel ? "primary" : "", error, async () => {
			await openSample();
			closeDialog();
			await dismissSetup();
		});
		setOff(open, hasSample ? null : OFF.no_sample);
		const ownLook = hasSample || hasModel ? "" : "primary";
		const own = el("button", {className: ownLook, textContent: TIPS.add_model.name, dataset: tip("add_model")});
		own.onclick = () => showAddModel(() => showSetup(state.setup));
		const text = "New here? Open the sample: a small character with a few animations to try everything on. Or add a character "
			+ "of your own, from a GLB, FBX, OBJ or Blender file.";
		first.replaceChildren(
			el("h3", {textContent: hasModel ? "Open a model" : "Your first model"}),
			el("p", {textContent: text}),
			el("div", {className: "first-buttons"}, open, own),
			error,
		);
	}

	/** Draw the panel again. What is missing comes first. A control that stays, as the AI's do, keeps the focus. */
	function draw() {
		const focused = document.activeElement;
		const {checks} = state.setup;
		// Opening a model has its own block.
		const listed = checks.filter(({fix}) => fix?.kind !== "action" || fix.action === "shortcut");
		const isNeeded = (check) => check.state !== "optional";
		const needed = listed.filter(isNeeded).sort((one, two) => (two.state === "missing") - (one.state === "missing"));
		const optional = listed.filter((check) => !isNeeded(check));
		status.textContent = describe(state.setup);
		status.classList.toggle("ready", state.setup.ready);
		needs.replaceChildren(...needed.map(buildCheck));
		extras.replaceChildren(...optional.map(buildCheck));
		extrasHead.hidden = optional.length === 0;
		drawFirst(state.setup);
		if (panel.contains(focused) && focused !== document.activeElement) {
			focused.focus({preventScroll: true});
		}
	}

	/** Look again when the user comes back, perhaps from installing something. */
	function onReturn() {
		if (!panel.isConnected) {
			removeEventListener("focus", onReturn);
			return;
		}
		// Not while a path is being typed, which a new drawing would drop.
		if (!panel.contains(document.activeElement) || !document.activeElement.matches("input")) {
			guarded(refresh);
		}
	}

	again.onclick = async () => {
		setOff(again, OFF.busy);
		await guarded(refresh);
		setOff(again, null);
	};
	done.onclick = () => {
		closeDialog();
		guarded(dismissSetup);
	};
	draw();
	openDialog(panel);
	addEventListener("focus", onReturn);
}
