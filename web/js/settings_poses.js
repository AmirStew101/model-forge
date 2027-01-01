// The audit's test poses in Settings: one line for each bone a pose turns.

import {changeModel} from "./actions.js";
import {buildBoneSelect} from "./bones.js";
import {buildNumber, buildText} from "./controls.js";
import {el, fillField, setOff, tip} from "./dom.js";
import {state} from "./state.js";
import {OFF} from "./tips_text.js";

/** The most a bone can be turned about an axis, in degrees. */
const TURN = {min: -180, max: 180, step: 5};

/** Read the model's poses as lines {pose, bone, turn}. */
function readLines() {
	return Object.entries(state.model.test_poses ?? {}).flatMap(([pose, bones]) => (
		Object.entries(bones).map(([bone, turn]) => ({pose, bone, turn}))
	));
}

/** Build the block of the test poses. */
export function buildTestPoses() {
	const list = el("div", {className: "poses"});
	const error = el("p", {className: "form-error", role: "alert"});
	const add = el("button", {textContent: "Add test pose", dataset: tip("pose_line_add")});
	let lines = readLines();

	/** Bring the button up to date: one line is finished before the next begins. */
	function drawAdd() {
		setOff(add, lines.some((line) => !line.pose || !line.bone) ? OFF.pose_line_open : null);
	}

	/** Keep the lines that say everything. One still being filled in waits. */
	async function save() {
		error.textContent = "";
		drawAdd();
		const poses = {};
		for (const {pose, bone, turn} of lines.filter((line) => line.pose && line.bone)) {
			poses[pose] = {...poses[pose], [bone]: turn};
		}
		try {
			await changeModel({test_poses: Object.keys(poses).length > 0 ? poses : null});
			// The lines that say everything are kept now, so what their fields hold is no longer unsaved.
			for (const {element} of lines.filter((line) => line.pose && line.bone)) {
				element.querySelectorAll("input").forEach((input) => fillField(input, input.value));
			}
		}
		catch (failure) {
			error.textContent = failure.message;
		}
	}

	/** Build one line. Its answers go into `line`. */
	function buildLine(line) {
		/** Set up a control for one answer. */
		function connect(control, tipName, value, take) {
			control.write(value);
			control.root.dataset.tip = tipName;
			control.listen(() => {
				try {
					take(control.read());
					save();
				}
				catch (failure) {
					error.textContent = failure.message;
				}
			});
			return control.root;
		}

		const name = connect(buildText({placeholder: "Pose name"}), "pose_line_name", line.pose, (pose) => {
			line.pose = pose;
		});
		const bone = connect(buildBoneSelect(), "pose_line_bone", line.bone, (chosen) => {
			line.bone = chosen;
		});
		const turns = ["X", "Y", "Z"].map((axis, index) => {
			const number = connect(buildNumber(TURN), "pose_line_turn", line.turn[index], (degrees) => {
				line.turn = line.turn.with(index, degrees);
			});
			return el("span", {className: "axis"}, el("span", {className: "dim", textContent: axis}), number);
		});
		const remove = el("button", {
			className: "quiet",
			textContent: "×",
			"aria-label": "Remove",
			dataset: tip("pose_line_remove"),
		});
		remove.onclick = () => {
			lines = lines.filter((other) => other !== line);
			draw();
			save();
		};
		line.element = el("div", {className: "pose-line"}, name, bone, el("span", {className: "turns"}, ...turns), remove);
		return line.element;
	}

	/** Draw the lines again. */
	function draw() {
		const none = el("p", {className: "hint", textContent: "None yet"});
		list.replaceChildren(...(lines.length > 0 ? lines.map(buildLine) : [none]));
		drawAdd();
	}

	add.onclick = () => {
		lines.push({pose: "", bone: "", turn: [0, 0, 0]});
		draw();
		list.lastElementChild.querySelector("input").focus();
	};
	draw();
	const head = el("div", {className: "block-head", dataset: tip("test_poses")}, el("h4", {textContent: "Test poses"}), add);
	return el("section", {}, head, list, error);
}
