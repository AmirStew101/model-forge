// The Send to game tab of Settings: where the open model goes in the game, and what runs after it.

import {changeModel} from "./actions.js";
import {previewSend} from "./api.js";
import {buildSetting, buildText} from "./controls.js";
import {el} from "./dom.js";
import {buildFileRow, fileName} from "./file_row.js";
import {describePlan} from "./game.js";
import {state} from "./state.js";
import {OFF} from "./tips_text.js";

/** A file name made from the model's name. */
const ownName = (ending) => `${state.model.id.replaceAll("-", "_")}${ending}`;

/** Build the Send to game tab. */
export function buildGame(root, settings) {
	const inside = () => settings.game_dir;
	const command = {title: "Choose the folder it runs in", want: "folder", inside, empty: "path_default", placeholder: "The game folder"};
	const controls = {
		glb_to: buildFileRow({ext: [".glb"], title: "Where the GLB goes", inside, newName: () => ownName(".glb"), empty: "path_clear"}),
		events_to: buildFileRow({
			ext: [".json"],
			title: "Where the events file goes",
			inside,
			newName: () => {
				const {events} = state.model.source;
				return events ? fileName(events) : ownName(".json");
			},
			empty: "path_clear",
		}),
		then_run: buildText({isCommand: true, placeholder: "Nothing"}),
		run_in: buildFileRow(command),
	};
	const plan = el("ul", {className: "question-lines"});

	/** Turn off what means nothing without a place for the GLB, and say what a send would write now. */
	async function refresh() {
		const place = settings.game_dir ? null : OFF.no_game_dir;
		const reason = place ?? (state.model.game?.glb_to ? null : OFF.no_glb_target);
		controls.glb_to.setOff(place);
		["events_to", "then_run", "run_in"].forEach((name) => controls[name].setOff(reason));
		let lines = [reason];
		if (!reason) {
			try {
				lines = describePlan(await previewSend(state.model.id, state.model.current));
			}
			catch (failure) {
				lines = [failure.message];
			}
		}
		plan.replaceChildren(...lines.map((textContent) => el("li", {textContent})));
	}

	const rows = Object.entries(controls).map(([name, control]) => (
		buildSetting(`game_${name}`, control, state.model.game?.[name], async (value) => {
			const target = name === "glb_to" ? value : state.model.game?.glb_to;
			await changeModel({game: target ? {...state.model.game, [name]: value || null} : null});
			await refresh();
			// The server gives the full path back.
			return state.model.game?.[name] ?? "";
		})
	));
	root.append(...rows, el("section", {className: "card"}, el("h4", {textContent: "What a send would do now"}), plan));
	refresh();
}
