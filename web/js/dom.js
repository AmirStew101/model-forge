// Small helpers for building page elements and writing values the same way everywhere.

/**
 * Create an element. Properties are set on the element itself, so `className` and `onclick` work;
 * `style` and `dataset` take objects, and names with a dash, such as `aria-label`, become attributes.
 */
export function el(tag, properties = {}, ...children) {
	const element = document.createElement(tag);
	for (const [name, value] of Object.entries(properties)) {
		if (name === "style" || name === "dataset") {
			Object.assign(element[name], value);
		}
		else if (name.includes("-") || name === "role") {
			element.setAttribute(name, value);
		}
		else {
			element[name] = value;
		}
	}
	element.append(...children.filter((child) => child !== null && child !== undefined));
	return element;
}

/** Data for an element that has a description: its name in TIPS, and a line about this very element if there is one. */
export function tip(name, lead) {
	return lead ? {tip: name, tipLead: lead} : {tip: name};
}

/** Change the line about an element in its description. */
export function setTipLead(element, lead) {
	element.dataset.tipLead = lead;
}

/**
 * Turn a control off with the reason, or on with null. It keeps getting the pointer, so its description can say why it
 * is off; tips.js keeps a press on it from doing anything.
 */
export function setOff(control, reason) {
	control.setAttribute("aria-disabled", String(reason !== null));
	if (reason === null) {
		delete control.dataset.off;
	}
	else {
		control.dataset.off = reason;
	}
}

/** Whether a control is off. */
export function isOff(control) {
	return control.getAttribute("aria-disabled") === "true";
}

/** Mark a button as switched on or off, for the eye and for a screen reader. */
export function setPressed(button, pressed) {
	button.setAttribute("aria-pressed", String(pressed));
}

/** Write seconds with two decimals, such as "0.75 s". */
export function formatSeconds(seconds) {
	return `${seconds.toFixed(2)} s`;
}

/** Write one frame or a range, such as "18" or "25.5–28". Parts of a frame keep one decimal. */
export function formatFrames(first, last) {
	const [start, end] = [first, last ?? first].map((frame) => String(Number(frame.toFixed(1))));
	return start === end ? start : `${start}–${end}`;
}

/** Write what a model without a checker config is checked for. `limbs` has `legs_checked` and `knees_checked`, or is null. */
export function formatGeneralChecks(limbs) {
	const legs = limbs?.legs_checked ?? 0;
	const joints = (limbs?.knees_checked ?? 0) > 0 ? "feet and knees" : "feet";
	const covered = legs > 0 ? `, and the ${joints} of ${legs} ${legs === 1 ? "leg" : "legs"}` : "";
	return `General checks: sudden jumps${covered}`;
}

/** Show a value the app has in a field. Until the person changes it, Refresh does not count the field as unsaved. */
export function fillField(input, value) {
	input.value = value ?? "";
	input.defaultValue = input.value;
}

/** Write how long a running job has taken, such as "1:05". */
export function jobTime(job) {
	const whole = Math.max(0, Math.floor((Date.now() - Date.parse(job.started)) / 1000));
	return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** Write what a waiting or running job is doing, such as "In work 1:05, Checking". */
export function workText(job) {
	if (job.status === "queued") {
		return "In work, waiting";
	}
	return [`In work ${jobTime(job)}`, job.step].filter(Boolean).join(", ");
}

/** Write a measured value: numbers with at most three decimals, anything else as it is. */
export function formatValue(value) {
	if (typeof value === "number") {
		return String(Number(value.toFixed(3)));
	}
	return String(value);
}

/** Name of a version, such as "v2 · Before the retime" or "v3 · pending". */
export function versionName(version) {
	const status = version.status === "pending" ? "pending" : "";
	return [`v${version.n}`, version.label, status].filter(Boolean).join(" · ");
}

/** Write a date from the API in the reader's own format and time zone. */
export function formatDate(value) {
	const date = new Date(value);
	if (Number.isNaN(date.getTime())) {
		return String(value);
	}
	return date.toLocaleString(undefined, {dateStyle: "medium", timeStyle: "short"});
}
