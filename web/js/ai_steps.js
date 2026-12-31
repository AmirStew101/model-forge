// What the chosen AI program still needs before it can work, such as signing in: its steps, each with its control.

import {chosenProvider} from "./ai_providers.js";
import {doAiStep, getSettings, putSettings} from "./api.js";
import {buildSwitch} from "./controls.js";
import {el, setOff, tip} from "./dom.js";
import {OFF, TIPS} from "./tips_text.js";

/** How often, and for how long, the app is asked to look again while the user does a step elsewhere, in milliseconds. */
const LOOK_EVERY = 5000;
const LOOK_FOR = 5 * 60 * 1000;

/** The look of a step's state, which is that of the Setup panel's checks, and its word. */
const STATES = {done: ["ok", "✓"], needed: ["missing", "Needed"], unknown: ["optional", "Not known"]};

/** Whether nothing is left to do. */
const isAllDone = (steps) => steps.every(({state}) => state === "done");

/**
 * Build the list. `settings` is brought up to date when a step changes something, and then `then` is called. Returns
 * {root, refresh}; `refresh` draws it again after `settings` has changed.
 */
export function buildAiSteps(settings, then) {
	const root = el("div", {className: "ai-steps"});
	/** The program whose steps show, what was said about each step since, and whether the list is open. */
	let shown = null;
	let answers = new Map();
	let isOpen = false;
	/** What is drawn now, so that looking again changes nothing on the page while nothing has changed. */
	let drawn = "";
	/** The look that goes on now. An older one stops when it sees another here. */
	let looking = null;

	/** The chosen program's steps. */
	const stepsNow = () => chosenProvider(settings)?.steps ?? [];

	/** Say something under a step. */
	function answer(step, text, isError) {
		answers.set(step.id, {text, isError});
		refresh();
	}

	/** Take in new settings. What else shows this program is drawn again only when it has changed. */
	async function take(values) {
		const before = JSON.stringify(chosenProvider(settings));
		const open = new Set(stepsNow().filter(({state}) => state !== "done").map(({id}) => id));
		Object.assign(settings, values);
		// What to do in a window that was opened means nothing once it is done.
		stepsNow().filter(({id, state}) => state === "done" && open.has(id)).forEach(({id}) => answers.delete(id));
		refresh();
		if (JSON.stringify(chosenProvider(settings)) !== before) {
			await then();
		}
	}

	/**
	 * Look again every few seconds, because the user is signing in outside this window. It ends when every step is done,
	 * when the list has gone from the page or shows another program, and after a few minutes.
	 */
	async function lookAgain() {
		const own = {};
		const id = shown;
		const giveUp = Date.now() + LOOK_FOR;
		looking = own;
		/** Whether there is still something to wait for. */
		const goesOn = () => looking === own && root.isConnected && shown === id && !isAllDone(stepsNow()) && Date.now() < giveUp;
		while (goesOn()) {
			await new Promise((resolve) => {
				setTimeout(resolve, LOOK_EVERY);
			});
			if (!goesOn()) {
				return;
			}
			// One look that fails says nothing about the step, so the next one simply tries again.
			const values = await getSettings(id).catch(() => null);
			if (values && looking === own && shown === id) {
				await take(values);
			}
		}
	}

	/** Build a step's button. The app opens a window, and says what to do there. */
	function buildButton(step) {
		const className = step.state === "done" ? "quiet" : "";
		const dataset = {...tip("ai_step_run"), step: step.id};
		const button = el("button", {type: "button", className, textContent: step.action.label, dataset});
		button.onclick = async () => {
			setOff(button, OFF.busy);
			try {
				const {text} = await doAiStep(shown, step.id);
				answer(step, text, false);
				lookAgain();
			}
			catch (error) {
				answer(step, error.message, true);
			}
			setOff(button, null);
		};
		return button;
	}

	/** Build a step's switch, which is one of the server's settings. */
	function buildStepSwitch(step) {
		const {setting} = step.action;
		const control = buildSwitch(step.title);
		Object.assign(control.root.dataset, tip("ai_step_switch"), {step: step.id});
		control.write(settings[setting]);
		control.listen(async () => {
			try {
				const values = await putSettings({[setting]: control.read()});
				answers.delete(step.id);
				await take(values);
			}
			catch (error) {
				control.write(settings[setting]);
				answer(step, error.message, true);
			}
		});
		return control.root;
	}

	/** Build one step: its state, its name and its control, with what there is to say under them. */
	function buildStep(step) {
		const [look, word] = STATES[step.state];
		const said = answers.get(step.id);
		const buildControl = step.action?.kind === "switch" ? buildStepSwitch : buildButton;
		const head = el(
			"div",
			{className: "ai-step-head"},
			el("span", {className: `check-mark ${look}`, textContent: word}),
			el("b", {textContent: step.title}),
			step.action && buildControl(step),
		);
		const answered = said && el("p", {className: said.isError ? "form-error" : "ai-step-answer", textContent: said.text});
		return el("li", {dataset: tip("ai_step")}, head, el("p", {textContent: step.text}), answered);
	}

	/** Build the one line that is enough while there is nothing to do. */
	function buildReady() {
		const {name} = TIPS.ai_steps_show;
		const show = el("button", {type: "button", className: "quiet", textContent: name, dataset: tip("ai_steps_show")});
		show.onclick = () => {
			isOpen = true;
			refresh();
		};
		const mark = el("span", {className: "check-mark ok", textContent: "✓"});
		return el("div", {className: "ai-step-head"}, mark, el("b", {textContent: "Ready"}), show);
	}

	/** Draw what the chosen program needs now. The control that has the focus keeps it. */
	function refresh() {
		const id = chosenProvider(settings)?.id ?? null;
		const steps = stepsNow();
		if (id !== shown) {
			shown = id;
			answers = new Map();
			isOpen = false;
		}
		// A list that was there to be worked on stays, so nothing goes from under the pointer when its last step is done.
		isOpen ||= !isAllDone(steps);
		const next = JSON.stringify([id, steps, [...answers], isOpen]);
		if (next === drawn) {
			return;
		}
		drawn = next;
		const hadFocus = root.contains(document.activeElement);
		const focused = hadFocus ? document.activeElement.dataset.step : undefined;
		root.hidden = steps.length === 0;
		root.replaceChildren(isOpen ? el("ol", {}, ...steps.map(buildStep)) : buildReady());
		if (hadFocus) {
			(root.querySelector(`[data-step="${focused}"]`) ?? root.querySelector("[data-step]"))?.focus();
		}
	}

	refresh();
	return {root, refresh};
}
