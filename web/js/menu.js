// The right-click menu. Elements say what theirs holds with setMenu; the browser's own menu opens only in text fields.

import {el, setOff, tip} from "./dom.js";
import {TIPS} from "./tips_text.js";

/** What builds the menu of an element: a function of the event that returns entries, or null for no menu. */
const builders = new WeakMap();

/** The open menu's element, or null. */
let menu = null;

/** What had the keyboard before the menu opened. */
let focusedBefore = null;

/**
 * Give an element, and everything in it without a menu of its own, a right-click menu. `build` gets the event and
 * returns a list of entries. An entry is null, which is left out, "line", which draws a line, or
 * {tip, label?, off?, pressed?, run}: its name in TIPS, another label for it, why it is off, whether it is switched on,
 * and what it does.
 */
export function setMenu(element, build) {
	builders.set(element, build);
}

/** Whether a menu is open. */
export function isMenuOpen() {
	return menu !== null;
}

/** Close the menu and give the keyboard back. */
export function closeMenu() {
	if (menu) {
		menu.remove();
		menu = null;
		focusedBefore?.focus?.();
	}
}

/** Build one entry's button. */
function buildEntry(entry) {
	const {name, keys} = TIPS[entry.tip];
	const button = el(
		"button",
		{role: "menuitem", dataset: tip(entry.tip)},
		el("span", {className: "menu-check", textContent: entry.pressed ? "✓" : ""}),
		el("span", {className: "menu-label", textContent: entry.label ?? name}),
		keys ? el("kbd", {textContent: keys}) : null,
	);
	setOff(button, entry.off ?? null);
	button.onclick = () => {
		closeMenu();
		entry.run();
	};
	return button;
}

/** Leave out missing entries, and lines with nothing on one side of them. */
function tidy(entries) {
	const present = entries.filter(Boolean);
	return present.filter((entry, index) => (
		entry !== "line" || (index > 0 && index < present.length - 1 && present[index - 1] !== "line")
	));
}

/** Open a menu at a place in the window, moved in where it would stick out. */
function openMenu(x, y, entries) {
	closeMenu();
	focusedBefore = document.activeElement;
	menu = el("div", {className: "menu", role: "menu"});
	menu.append(...tidy(entries).map((entry) => (entry === "line" ? el("hr") : buildEntry(entry))));
	document.body.append(menu);
	menu.style.left = `${Math.max(0, Math.min(x, innerWidth - menu.offsetWidth - 4))}px`;
	menu.style.top = `${Math.max(0, Math.min(y, innerHeight - menu.offsetHeight - 4))}px`;
	menu.onkeydown = moveWithKeys;
	menu.querySelector("button")?.focus({focusVisible: false});
}

/** Go through the entries with the arrow keys; Escape closes. No key reaches the rest of the page. */
function moveWithKeys(event) {
	event.stopPropagation();
	if (event.key === "Escape" || event.key === "Tab") {
		event.preventDefault();
		closeMenu();
		return;
	}
	const step = {ArrowDown: 1, ArrowUp: -1}[event.key];
	if (step) {
		event.preventDefault();
		const buttons = [...menu.querySelectorAll("button")];
		const next = buttons.indexOf(document.activeElement) + step;
		buttons[(next + buttons.length) % buttons.length].focus();
	}
}

/** The entries for the place that was right-clicked, or null. */
function entriesFor(event) {
	for (let element = event.target; element; element = element.parentElement) {
		const build = builders.get(element);
		if (build) {
			return build(event);
		}
	}
	return null;
}

/** Start answering right clicks on the whole page. */
export function buildMenus() {
	document.addEventListener("contextmenu", (event) => {
		if (event.target.matches("textarea, input:not([type='number'], [type='range'], [type='checkbox'])")) {
			return;
		}
		event.preventDefault();
		if (menu?.contains(event.target)) {
			return;
		}
		const entries = entriesFor(event);
		if (entries) {
			openMenu(event.clientX, event.clientY, entries);
		}
		else {
			closeMenu();
		}
	});
	document.addEventListener("pointerdown", (event) => {
		if (menu && !menu.contains(event.target)) {
			closeMenu();
		}
	}, true);
	addEventListener("blur", closeMenu);
	addEventListener("resize", closeMenu);
}
