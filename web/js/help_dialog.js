// The Help window: the subjects on the left and the page of the chosen one beside them.

import {buildVersionLine} from "./app_version.js";
import {buildDialogHead, openDialog} from "./dialogs.js";
import {el, tip} from "./dom.js";
import {HELP} from "./help_text.js";
import {buildMarkdown} from "./markdown.js";
import {showSetup} from "./setup_panel.js";
import {TIPS} from "./tips_text.js";

/** Title of the page read last, so Help opens there again. */
let lastRead = HELP[0].title;

/** Open Help. */
export function showHelp() {
	const page = el("article", {className: "dialog-body", tabIndex: 0});
	const buttons = HELP.map(({title}) => {
		const button = el("button", {className: "row", textContent: title, dataset: tip("help_page")});
		button.onclick = () => read(title);
		return button;
	});

	const setup = el("button", {className: "primary", textContent: TIPS.setup_open.name, dataset: tip("setup_open")});
	setup.onclick = () => showSetup();

	/** Show the page with this title. */
	function read(title) {
		lastRead = title;
		const {text, hasSetup} = HELP.find((entry) => entry.title === title);
		page.replaceChildren(el("h3", {textContent: title}), ...(hasSetup ? [setup] : []), buildMarkdown(text));
		page.scrollTop = 0;
		buttons.forEach((button) => button.setAttribute("aria-current", String(button.textContent === title)));
	}

	const columns = el("div", {className: "help-columns"}, el("nav", {}, ...buttons, buildVersionLine()), page);
	openDialog(el("div", {className: "window help"}, buildDialogHead("Help"), columns));
	read(lastRead);
}
