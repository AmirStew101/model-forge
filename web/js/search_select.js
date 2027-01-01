// A dropdown for a long list, which is searched by typing.

import {setAllOff} from "./controls.js";
import {el, fillField} from "./dom.js";

/**
 * Build the dropdown, which is a control as controls.js describes them. `groups` is a list of {title, names}; the answer
 * is one of the names, or "" while nothing is chosen.
 */
export function buildSearchSelect(groups, placeholder) {
	const input = el("input", {
		role: "combobox",
		"aria-expanded": "false",
		"aria-autocomplete": "list",
		autocomplete: "off",
		spellcheck: false,
		placeholder,
	});
	const list = el("div", {className: "search-list", role: "listbox", hidden: true});
	const root = el("span", {className: "search-select"}, input, list);
	let chosen = "";
	let onChange = () => {};

	/** The lines showing that can be chosen. */
	const options = () => [...list.querySelectorAll("[role='option']")];

	/** Mark one line as the one Enter takes. */
	function mark(option) {
		options().forEach((other) => other.setAttribute("aria-selected", String(other === option)));
		option?.scrollIntoView({block: "nearest"});
	}

	/** Close the list and show the answer again. */
	function close() {
		list.hidden = true;
		input.setAttribute("aria-expanded", "false");
		input.value = chosen;
	}

	/** Take a name as the answer. */
	function take(name) {
		const isNew = name !== chosen;
		chosen = name;
		close();
		if (isNew) {
			onChange();
		}
	}

	/** Build the line of one name. */
	function buildOption(name) {
		const option = el("div", {role: "option", textContent: name});
		// On the press, because the field loses the focus with it and closes the list.
		option.onpointerdown = (event) => {
			event.preventDefault();
			take(name);
		};
		return option;
	}

	/** Open the list with the names that hold `text`, over everything that would cut it off. */
	function open(text) {
		const lines = groups.flatMap(({title, names}) => {
			const fitting = names.filter((name) => name.toLowerCase().includes(text.toLowerCase()));
			return fitting.length > 0 ? [el("p", {className: "dim", textContent: title}), ...fitting.map(buildOption)] : [];
		});
		list.replaceChildren(...(lines.length > 0 ? lines : [el("p", {className: "dim", textContent: "Nothing by that name"})]));
		list.hidden = false;
		input.setAttribute("aria-expanded", "true");
		const box = input.getBoundingClientRect();
		const under = innerHeight - box.bottom - 12;
		const over = box.top - 12;
		const isUnder = under >= 200 || under >= over;
		Object.assign(list.style, {
			left: `${box.left}px`,
			width: `${box.width}px`,
			maxHeight: `${Math.min(260, isUnder ? under : over)}px`,
			top: isUnder ? `${box.bottom + 2}px` : "auto",
			bottom: isUnder ? "auto" : `${innerHeight - box.top + 2}px`,
		});
		mark(options().find((option) => option.textContent === chosen) ?? options()[0]);
	}

	/** Open the whole list, with the text marked so that typing replaces it. */
	function openAll() {
		if (list.hidden && !input.readOnly) {
			input.select();
			open("");
		}
	}

	input.onfocus = openAll;
	input.onclick = openAll;
	input.oninput = () => open(input.value);
	input.onblur = close;
	input.onkeydown = (event) => {
		if (event.key === "ArrowDown" || event.key === "ArrowUp") {
			event.preventDefault();
			if (list.hidden) {
				openAll();
				return;
			}
			const all = options();
			const now = all.findIndex((option) => option.getAttribute("aria-selected") === "true");
			mark(all[Math.min(all.length - 1, Math.max(0, now + (event.key === "ArrowDown" ? 1 : -1)))]);
		}
		else if (event.key === "Enter" && !list.hidden) {
			event.preventDefault();
			const marked = options().find((option) => option.getAttribute("aria-selected") === "true");
			if (marked) {
				take(marked.textContent);
			}
		}
		else if (event.key === "Escape" && !list.hidden) {
			// It closes the list and not the window around it.
			event.stopPropagation();
			close();
		}
	};
	return {
		root,
		read: () => chosen,
		write: (name) => {
			chosen = name ?? "";
			fillField(input, chosen);
		},
		listen: (changed) => {
			onChange = changed;
		},
		setOff: (reason) => setAllOff([input], reason),
	};
}
