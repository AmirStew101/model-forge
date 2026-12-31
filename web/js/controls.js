// The controls a setting can have, one for each kind of answer, and the row that names one and saves it.
//
// A control is {root, read, write, listen, setOff}: its element, its answer, a way to show another answer, a function
// that gets a callback for when the user has changed it, and one that turns it off with a reason or on with null.

import {el, setOff, tip} from "./dom.js";
import {TIPS} from "./tips_text.js";

/** How long "Saved" stays beside a setting, in milliseconds. */
const SAVED_MILLISECONDS = 1600;

/** Turn some elements of a control off with the reason, or on with null. Text fields also stop taking text. */
export function setAllOff(elements, reason) {
	elements.forEach((element) => {
		setOff(element, reason);
		if (element.matches("input:not([type='checkbox'], [type='range'])")) {
			element.readOnly = reason !== null;
		}
	});
}

/** A text box. `isCommand` gives it letters of one width. */
export function buildText({placeholder = "", isCommand = false} = {}) {
	const className = isCommand ? "command" : "";
	const root = el("input", {className, placeholder, autocomplete: "off", spellcheck: false});
	return {
		root,
		read: () => root.value.trim(),
		write: (value) => {
			root.value = value ?? "";
		},
		listen: (changed) => {
			root.onchange = changed;
		},
		setOff: (reason) => setAllOff([root], reason),
	};
}

/** A switch. */
export function buildSwitch(label) {
	const root = el("input", {type: "checkbox", role: "switch", className: "switch", "aria-label": label});
	return {
		root,
		read: () => root.checked,
		write: (value) => {
			root.checked = value;
		},
		listen: (changed) => {
			root.onchange = changed;
		},
		setOff: (reason) => setAllOff([root], reason),
	};
}

/**
 * A number with its unit and a button on each side that steps it. `hasSlider` puts a slider beside it, and
 * `placeholder` says what an empty field means; without one it may not be empty.
 */
export function buildNumber({min, max, step, unit = "", hasSlider = false, placeholder}) {
	const isRequired = placeholder === undefined;
	const bounds = {min, max: max ?? "", step: "any", required: isRequired};
	const input = el("input", {type: "number", ...bounds, placeholder: placeholder ?? ""});
	const less = el("button", {type: "button", textContent: "−", "aria-label": "Less", dataset: tip("step_less")});
	const more = el("button", {type: "button", textContent: "+", "aria-label": "More", dataset: tip("step_more")});
	const slider = hasSlider ? el("input", {type: "range", min, max, step, "aria-label": "Slider"}) : null;
	const field = el("span", {className: "number"}, less, input, more);
	const unitLabel = unit ? el("span", {className: "dim unit", textContent: unit}) : null;
	const root = el("span", {className: "number-row"}, field, unitLabel, slider);
	/** Decimals of a step, so 0.1 three times is 0.3. */
	const decimals = (String(step).split(".")[1] ?? "").length;
	let onChange = () => {};

	/** Show a number, or nothing for null. */
	function write(value) {
		input.value = value ?? "";
		if (slider) {
			slider.value = value ?? min;
		}
	}

	/** Go to the next whole step up or down, inside the bounds. An empty field starts at the first step up. */
	function go(direction) {
		const from = Number.isFinite(input.valueAsNumber) ? input.valueAsNumber : 0;
		const next = Math.round(from / step + direction) * step;
		if (input.value !== "" || direction > 0) {
			write(Number(Math.min(max ?? Infinity, Math.max(min, next)).toFixed(decimals)));
			onChange();
		}
	}

	less.onclick = () => go(-1);
	more.onclick = () => go(1);
	input.onkeydown = (event) => {
		if (event.key === "ArrowUp" || event.key === "ArrowDown") {
			event.preventDefault();
			go(event.key === "ArrowUp" ? 1 : -1);
		}
	};
	input.onchange = () => onChange();
	if (slider) {
		slider.oninput = () => {
			input.value = slider.value;
		};
		slider.onchange = () => onChange();
	}
	return {
		root,
		read: () => {
			if (!input.checkValidity()) {
				throw new Error(max === undefined ? `Give a number of at least ${min}.` : `Give a number from ${min} to ${max}.`);
			}
			return input.value === "" ? null : input.valueAsNumber;
		},
		write,
		listen: (changed) => {
			onChange = changed;
		},
		setOff: (reason) => setAllOff([less, input, more, slider].filter(Boolean), reason),
	};
}

/** A slider with its value beside it. `describe` writes the value, and `live` gets it while the slider moves. */
export function buildSlider({min, max, step, describe, live = () => {}}) {
	const slider = el("input", {type: "range", min, max, step});
	const value = el("output");
	/** Write the value beside the slider. */
	const draw = () => value.replaceChildren(describe(slider.valueAsNumber));
	slider.oninput = () => {
		draw();
		live(slider.valueAsNumber);
	};
	return {
		root: el("span", {className: "slider-row"}, slider, value),
		read: () => slider.valueAsNumber,
		write: (number) => {
			slider.value = number;
			draw();
		},
		listen: (changed) => {
			slider.onchange = changed;
		},
		setOff: (reason) => setAllOff([slider], reason),
	};
}

/** The value that stands for an answer that is not in the list. */
const OTHER = "\u0000other";

/**
 * A dropdown of `options` as {value, label}. `other` adds a last entry with that text, which opens a text box for an
 * answer that is not in the list.
 */
export function buildDropdown(options, other = null) {
	const select = el("select");
	const own = buildText();
	const root = el("span", {className: "dropdown"}, select, own.root);
	let onChange = () => {};
	select.append(...options.map(({value, label}) => el("option", {value, textContent: label})));
	if (other) {
		select.append(el("option", {value: OTHER, textContent: other}));
	}

	/** Show an answer. One that is not in the list shows in the text box. */
	function write(value) {
		const isListed = options.some((option) => option.value === value);
		if (!isListed && !other) {
			select.append(el("option", {value, textContent: value}));
			options.push({value, label: value});
		}
		select.value = isListed || !other ? value : OTHER;
		own.root.hidden = select.value !== OTHER;
		own.write(value);
	}

	select.onchange = () => {
		own.root.hidden = select.value !== OTHER;
		if (select.value === OTHER) {
			own.write("");
			own.root.focus();
			return;
		}
		onChange();
	};
	own.listen(() => {
		if (own.read()) {
			onChange();
		}
	});
	own.root.hidden = true;
	return {
		root,
		read: () => (select.value === OTHER ? own.read() : select.value),
		write,
		listen: (changed) => {
			onChange = changed;
		},
		setOff: (reason) => setAllOff([select, own.root], reason),
	};
}

/**
 * Build the row of a setting: its name, its control, and a word when it was kept. `save` gets the new answer and may
 * return the one to show; when it throws, the reason shows under the control and the old answer comes back. `note` is an
 * element for a line under the control. Returns the row's element.
 */
export function buildSetting(tipName, control, value, save, note = null) {
	const saved = el("span", {className: "saved", role: "status"});
	const error = el("p", {className: "form-error", role: "alert"});
	const name = el("span", {className: "setting-name", textContent: TIPS[tipName].name});
	const row = el("div", {className: "setting", dataset: tip(tipName)}, name, control.root, saved, error, note);
	let shown = value;
	let timer = null;
	control.write(value);
	control.root.querySelector("input, select")?.setAttribute("aria-label", TIPS[tipName].name);
	if (control.root.matches("input")) {
		control.root.setAttribute("aria-label", TIPS[tipName].name);
	}
	control.listen(async () => {
		error.textContent = "";
		try {
			const answer = control.read();
			shown = (await save(answer)) ?? answer;
			control.write(shown);
			saved.textContent = "Saved";
			clearTimeout(timer);
			timer = setTimeout(() => {
				saved.textContent = "";
			}, SAVED_MILLISECONDS);
		}
		catch (failure) {
			saved.textContent = "";
			error.textContent = failure.message;
			control.write(shown);
		}
	});
	return row;
}
