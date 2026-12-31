// Turns Markdown into page elements. Every piece of text is set as text, so HTML in it only ever shows as written.

import {el} from "./dom.js";

/** The marks inside a line: code, bold, a link's label, and italics between stars. */
const INLINE = /`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\([^)]*\)|\*([^*\s][^*]*)\*/g;

const HEADING = /^(#{1,6})\s+(.*?)\s*#*$/;
const LIST_ITEM = /^(\s*)(?:[-*+]|(\d+)[.)])\s+(.*)$/;
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
const LINE_RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const FENCE = /^\s*(```|~~~)/;

/** Build the pieces of one line of text. */
function buildInline(text) {
	const pieces = [];
	let end = 0;
	for (const match of text.matchAll(INLINE)) {
		const [whole, code, bold, label, italic] = match;
		pieces.push(text.slice(end, match.index));
		if (code !== undefined) {
			pieces.push(el("code", {textContent: code}));
		}
		else if (bold !== undefined) {
			pieces.push(el("strong", {}, ...buildInline(bold)));
		}
		else if (label !== undefined) {
			pieces.push(label);
		}
		else {
			pieces.push(el("em", {textContent: italic}));
		}
		end = match.index + whole.length;
	}
	pieces.push(text.slice(end));
	return pieces;
}

/** Split a table's line into its cells. A bar written as \\| belongs to the text. */
function splitCells(line) {
	const inner = line.trim().replace(/^\|/, "").replace(/(?<!\\)\|$/, "");
	return inner.split(/(?<!\\)\|/).map((cell) => cell.trim().replaceAll("\\|", "|"));
}

/** Build one row of a table out of `th` or `td` cells. */
function buildRow(line, tag) {
	return el("tr", {}, ...splitCells(line).map((cell) => el(tag, {}, ...buildInline(cell))));
}

/** Whether a table starts at a line: a line with bars and a rule under it. */
function startsTable(lines, index) {
	return lines[index].includes("|") && TABLE_RULE.test(lines[index + 1] ?? "") && lines[index + 1].includes("-");
}

/** Whether a line starts something other than running text. */
function startsBlock(lines, index) {
	const line = lines[index];
	const single = [HEADING, LIST_ITEM, LINE_RULE, FENCE].some((pattern) => pattern.test(line));
	return line.trim() === "" || single || startsTable(lines, index);
}

/** Build a Markdown text as an element. */
export function buildMarkdown(text) {
	const root = el("div", {className: "markdown"});
	const lines = text.replaceAll("\r\n", "\n").split("\n");
	let index = 0;

	/** Take lines while `goes` holds for them and return them. */
	function take(goes) {
		const from = index;
		while (index < lines.length && goes(lines[index])) {
			index += 1;
		}
		return lines.slice(from, index);
	}

	while (index < lines.length) {
		const line = lines[index];
		const heading = HEADING.exec(line);
		if (line.trim() === "") {
			index += 1;
		}
		else if (FENCE.test(line)) {
			index += 1;
			root.append(el("pre", {textContent: take((entry) => !FENCE.test(entry)).join("\n")}));
			index += 1;
		}
		else if (heading) {
			index += 1;
			root.append(el(`h${Math.min(6, heading[1].length + 2)}`, {}, ...buildInline(heading[2])));
		}
		else if (LINE_RULE.test(line)) {
			index += 1;
			root.append(el("hr"));
		}
		else if (startsTable(lines, index)) {
			index += 2;
			const rows = take((entry) => entry.includes("|")).map((entry) => buildRow(entry, "td"));
			const table = el("table", {}, el("thead", {}, buildRow(line, "th")), el("tbody", {}, ...rows));
			root.append(el("div", {className: "table-frame"}, table));
		}
		else if (LIST_ITEM.test(line)) {
			root.append(buildList(take((entry) => LIST_ITEM.test(entry) || /^\s+\S/.test(entry))));
		}
		else {
			index += 1;
			const rest = take(() => !startsBlock(lines, index));
			root.append(el("p", {}, ...buildInline([line, ...rest].join(" ").replace(/^>\s*/, ""))));
		}
	}
	return root;
}

/** Build a list. Deeper items are indented rather than nested; a line without a mark goes on with its item. */
function buildList(lines) {
	const list = el("ul");
	const items = [];
	for (const line of lines) {
		const match = LIST_ITEM.exec(line);
		if (match) {
			const [, indent, number, text] = match;
			items.push({level: Math.floor(indent.replaceAll("\t", "    ").length / 2), number, text});
		}
		else {
			items.at(-1).text += ` ${line.trim()}`;
		}
	}
	for (const {level, number, text} of items) {
		const mark = el("span", {className: "list-mark", textContent: number ? `${number}.` : "•"});
		list.append(el("li", {style: {marginLeft: `${level * 14}px`}}, mark, el("span", {}, ...buildInline(text))));
	}
	return list;
}
