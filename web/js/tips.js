// The descriptions that open when the pointer rests on a control or the keyboard reaches it.
//
// An element gets one through `tip` in dom.js: data-tip names its entry in TIPS, and data-tip-lead is a line about this
// very thing, such as a beat's own label. A control that is off (see setOff in dom.js) also says why.

import {el} from "./dom.js";
import {state} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Room between a description and its control, and between it and the window's edge, in pixels. */
const GAP = 8;

/** The element that shows the descriptions, set by buildTips. */
let bubble = null;

/** The control described or waited for, or null. */
let target = null;

/** Handle of the wait before a description opens. */
let timer = null;

/** The described element that holds a node, or null. */
function describedBy(node) {
	return node instanceof Element ? node.closest("[data-tip]") : null;
}

/** Fill the bubble with a control's description. */
function fill({dataset}) {
	const {name, text, keys} = TIPS[dataset.tip];
	const lead = dataset.tipLead;
	bubble.replaceChildren(...[
		el("b", {}, name, keys ? el("kbd", {textContent: keys}) : null),
		lead ? el("p", {className: "tip-lead", textContent: lead}) : null,
		dataset.off ? el("p", {className: "tip-off", textContent: dataset.off}) : null,
		el("p", {textContent: text}),
	].filter(Boolean));
}

/**
 * Find a place for the bubble beside a control: under it, over it, or at its right or left, whichever first has the
 * room. Returns {left, top}, or null when it would cover the control everywhere.
 */
function findPlace(box, width, height) {
	const fitX = (left) => Math.max(GAP, Math.min(left, innerWidth - width - GAP));
	const fitY = (top) => Math.max(GAP, Math.min(top, innerHeight - height - GAP));
	const places = [
		{left: fitX(box.left), top: box.bottom + GAP},
		{left: fitX(box.left), top: box.top - GAP - height},
		{left: box.right + GAP, top: fitY(box.top)},
		{left: box.left - GAP - width, top: fitY(box.top)},
	];
	return places.find(({left, top}) => (
		left >= 0 && top >= 0 && left + width <= innerWidth && top + height <= innerHeight
	)) ?? null;
}

/** Open the description of the control waited for. */
function open() {
	if (!target?.isConnected) {
		return;
	}
	fill(target);
	bubble.hidden = false;
	const place = findPlace(target.getBoundingClientRect(), bubble.offsetWidth, bubble.offsetHeight);
	if (place === null) {
		bubble.hidden = true;
		return;
	}
	bubble.style.left = `${place.left}px`;
	bubble.style.top = `${place.top}px`;
}

/** Close the description and forget the control. */
export function closeTip() {
	clearTimeout(timer);
	target = null;
	bubble.hidden = true;
}

/** Wait for a control's description. One that is already open or waited for is left alone. */
function waitFor(element) {
	if (element === target) {
		return;
	}
	closeTip();
	if (element) {
		target = element;
		timer = setTimeout(open, state.page.hoverDelay * 1000);
	}
}

/** Start describing controls on the whole page. */
export function buildTips() {
	bubble = el("div", {id: "tip", role: "tooltip", hidden: true});
	document.body.append(bubble);

	document.addEventListener("pointerover", (event) => {
		// While something is dragged the pointer passes over controls nobody asks about.
		waitFor(event.buttons === 0 ? describedBy(event.target) : null);
	});
	document.documentElement.addEventListener("pointerleave", closeTip);
	document.addEventListener("focusin", (event) => {
		if (event.target.matches(":focus-visible") && !event.target.matches("input, textarea")) {
			waitFor(describedBy(event.target));
		}
	});
	document.addEventListener("focusout", closeTip);
	document.addEventListener("wheel", closeTip, {passive: true});
	document.addEventListener("keydown", (event) => {
		if (event.key === "Escape") {
			closeTip();
		}
	});
	document.addEventListener("pointerdown", closeTip, true);

	blockOffControls();
}

/** Keep controls that are off from doing anything. A press on one opens its description, which says why it is off. */
function blockOffControls() {
	/** The control under an event that is off, or null. */
	function offControl({target: node}) {
		return node instanceof Element ? node.closest("[aria-disabled='true']") : null;
	}

	document.addEventListener("click", (event) => {
		const control = offControl(event);
		if (control) {
			event.preventDefault();
			event.stopPropagation();
			target = describedBy(control);
			open();
		}
	}, true);
	// A picker opens on the press itself, before there is a click, and with keys.
	document.addEventListener("mousedown", (event) => {
		if (offControl(event)?.matches("select")) {
			event.preventDefault();
		}
	}, true);
	document.addEventListener("keydown", (event) => {
		if (offControl(event)?.matches("select") && event.key !== "Tab") {
			event.preventDefault();
		}
	}, true);
}
