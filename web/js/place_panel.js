// The small panel over the view while a prop is placed: what the handle does, the same as numbers, Put back and Done.

import {buildAxisNumber, centimeters} from "./axis_number.js";
import {el, setOff, setPressed, tip} from "./dom.js";
import {floatPanel} from "./floating.js";
import {isPlacing, isWhereItWas, nudgePlaced, placeNumbers, putBack, setPlaceNumber, stopPlacing} from "./place.js";
import {placedProp} from "./props.js";
import {setState, state, watch} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/** The description of the numbers of each mode. */
const NUMBER_TIPS = {turn: "place_turn_axis", move: "place_move_axis"};

/** Build the row of one number. */
function buildRow(mode, axis) {
	/** What one of the numbers is in the panel, for one in the prop's own measure. */
	const size = () => (mode === "move" ? centimeters() : 1);
	const row = buildAxisNumber({
		mode,
		axis,
		label: axis.toUpperCase(),
		tipName: NUMBER_TIPS[mode],
		read: () => placeNumbers(mode)[axis] * size(),
		write: (value) => setPlaceNumber(mode, axis, value / size()),
		nudge: (distance) => nudgePlaced(mode, axis, distance / size()),
	});
	return {root: row.root, draw: () => row.draw(state.placeMode === mode, null)};
}

/** Build the panel. It shows only while a prop is placed. Returns what puts it in a free place, see floating.js. */
export function buildPlacePanel(root) {
	/** Build a button named after its description. */
	const button = (name, onclick, className = "") => (
		el("button", {className, textContent: TIPS[name].name, dataset: tip(name), onclick})
	);
	const title = el("b");
	const move = button("place_move", () => setState({placeMode: "move"}));
	const turn = button("place_turn", () => setState({placeMode: "turn"}));
	const back = button("place_back", putBack);
	const done = button("place_done", stopPlacing, "primary");
	const rows = ["move", "turn"].flatMap((mode) => ["x", "y", "z"].map((axis) => buildRow(mode, axis)));
	const head = el("div", {className: "pose-head", dataset: tip("place_head")}, title, el("div", {className: "segments"}, move, turn));
	const settle = floatPanel(root, "place", head);
	root.append(head, ...rows.map((row) => row.root), el("div", {className: "place-buttons"}, back, done));

	/** Show the panel as things are now. */
	function draw() {
		root.hidden = !isPlacing();
		if (root.hidden) {
			return;
		}
		title.textContent = placedProp().name;
		setPressed(move, state.placeMode === "move");
		setPressed(turn, state.placeMode === "turn");
		rows.forEach((row) => row.draw());
		setOff(back, isWhereItWas() ? OFF.not_placed : null);
		settle();
	}

	watch(["placing", "placeMode", "props", "rig"], draw);
	// Placing ends with its prop, and when Pose is turned on, which needs the handle.
	watch(["props", "posing"], () => {
		if (state.placing && (state.posing || !placedProp())) {
			stopPlacing();
		}
	});
	draw();
	return settle;
}
