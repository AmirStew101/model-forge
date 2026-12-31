// The sizes of the panels: dividers to drag, folding the side panels away, and keeping all of it for the next time.

import {el, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {dividerMenu} from "./menus.js";
import {DEFAULT_PAGE} from "./settings.js";
import {setPage, setState, state, watch} from "./state.js";

/** Smallest size of each panel in pixels: the width of the side ones, the height of the timeline. */
const SMALLEST = {left: 180, right: 230, bottom: 150};

/** Smallest size the view is left with. */
const VIEW_SMALLEST = {width: 320, height: 160};

/** How far one press of an arrow key moves a divider. */
const KEY_STEP = 10;

/** The divider and fold button of each panel by side, set by buildLayout. */
const parts = {};

/** The page elements that get the sizes. */
const workspace = document.getElementById("workspace");
const stage = document.getElementById("stage");

/** Name of the page setting that says whether a side panel is folded away. */
const foldName = (side) => (side === "left" ? "foldLeft" : "foldRight");

/** Keep a panel's size between its smallest and what the window has room for beside the others. */
function fitSize(side, size) {
	const {page} = state;
	let room = stage.clientHeight - VIEW_SMALLEST.height;
	if (side !== "bottom") {
		const other = side === "left" ? "right" : "left";
		const taken = page[foldName(other)] ? 0 : page[other];
		room = workspace.clientWidth - VIEW_SMALLEST.width - taken;
	}
	return Math.round(Math.max(SMALLEST[side], Math.min(size, room)));
}

/** Give the page the sizes that are set. */
function applySizes() {
	const {page} = state;
	for (const side of ["left", "right"]) {
		const folded = page[foldName(side)];
		const pointsLeft = (side === "left") !== folded;
		document.getElementById(side === "left" ? "clips" : "panels").hidden = folded;
		workspace.style.setProperty(`--${side}`, folded ? "0px" : `${fitSize(side, page[side])}px`);
		parts[side].fold.textContent = pointsLeft ? "‹" : "›";
		parts[side].fold.setAttribute("aria-expanded", String(!folded));
	}
	workspace.style.setProperty("--bottom", `${fitSize("bottom", page.bottom)}px`);
}

/** Put a panel back to its usual size, unfolded. */
export function resetPanel(side) {
	const patch = {[side]: DEFAULT_PAGE[side]};
	if (side !== "bottom") {
		patch[foldName(side)] = false;
	}
	setPage(patch);
}

/** Put every panel back. */
export function resetPanels() {
	["left", "right", "bottom"].forEach(resetPanel);
}

/** Open a tab of the right panel, bringing the panel back when it is folded away. */
export function showTab(tab) {
	if (state.page.foldRight) {
		setPage({foldRight: false});
	}
	setState({tab});
}

/** Change a panel's size by a distance the divider has moved, in pixels from where the panel was `from` in size. */
function moveDivider(side, from, distance) {
	// The left panel grows as its divider goes right; the other two grow the other way.
	const size = side === "left" ? from + distance : from - distance;
	setPage({[side]: fitSize(side, size), ...(side === "bottom" ? {} : {[foldName(side)]: false})});
}

/** Build the divider of a panel, with a button to fold it away for the side ones. */
function buildDivider(side) {
	const across = side === "bottom";
	const divider = el("div", {
		className: `divider divider-${side}`,
		role: "separator",
		tabIndex: 0,
		"aria-orientation": across ? "horizontal" : "vertical",
		"aria-label": "Divider",
		dataset: tip("divider"),
	});

	/** Where the drag began as {at, size}, or null. */
	let drag = null;
	const place = (event) => (across ? event.clientY : event.clientX);

	divider.onpointerdown = (event) => {
		if (event.button === 0 && event.target === divider) {
			event.preventDefault();
			divider.setPointerCapture(event.pointerId);
			const folded = !across && state.page[foldName(side)];
			drag = {at: place(event), size: folded ? 0 : fitSize(side, state.page[side])};
		}
	};
	divider.onpointermove = (event) => {
		if (drag && place(event) !== drag.at) {
			moveDivider(side, drag.size, place(event) - drag.at);
		}
	};
	divider.onlostpointercapture = () => {
		drag = null;
	};
	divider.ondblclick = (event) => {
		if (event.target === divider) {
			resetPanel(side);
		}
	};
	divider.onkeydown = (event) => {
		const steps = across ? {ArrowUp: -1, ArrowDown: 1} : {ArrowLeft: -1, ArrowRight: 1};
		if (steps[event.key]) {
			event.preventDefault();
			event.stopPropagation();
			moveDivider(side, fitSize(side, state.page[side]), steps[event.key] * KEY_STEP);
		}
	};
	setMenu(divider, () => dividerMenu(side));

	let fold = null;
	if (!across) {
		const name = side === "left" ? "Clip list" : "Clip details";
		fold = el("button", {className: "fold", "aria-label": name, dataset: tip("fold", name)});
		fold.onclick = () => setPage({[foldName(side)]: !state.page[foldName(side)]});
		divider.append(fold);
	}
	parts[side] = {divider, fold};
	return divider;
}

/** Add the dividers and give the panels the sizes from the last time. */
export function buildLayout() {
	workspace.append(buildDivider("left"), buildDivider("right"));
	stage.insertBefore(buildDivider("bottom"), document.getElementById("timeline"));
	applySizes();
	watch(["page"], applySizes);
	addEventListener("resize", applySizes);
}
