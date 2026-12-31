// The Changes tab: how the selected clip differs from the other version, and every clip that does.

import {selectClip, selectRemovedClip} from "./actions.js";
import {el, formatSeconds, formatValue, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {clipMenu} from "./menus.js";
import {guarded, movedClips, state, watch} from "./state.js";

/** Write tracks by name while they are few, otherwise their number. */
function countTracks(tracks) {
	return tracks.length <= 3 ? tracks.join(", ") : `${tracks.length} tracks`;
}

/** Describe one changed clip in short lines. */
function changeLines(entry) {
	if (entry.only_shapes) {
		return ["Only the number of shape keys"];
	}

	const {version, otherVersion} = state;
	const lines = [`${entry.tracks_differ} of ${entry.tracks} tracks`];
	if (entry.largest !== null) {
		lines.push(`Largest difference ${formatValue(entry.largest)} at ${entry.where}`);
	}
	if (entry.key_count_differs.length > 0) {
		lines.push(`Retimed or re-keyed: ${countTracks(entry.key_count_differs)}`);
	}
	if (entry.only_in_one.length > 0) {
		lines.push(`In one version only: ${countTracks(entry.only_in_one)}`);
	}
	if (entry.length_a !== entry.length_b) {
		const lengths = [`v${otherVersion} ${formatSeconds(entry.length_a)}`, `v${version} ${formatSeconds(entry.length_b)}`];
		lines.push(`Length ${lengths.join(", ")}`);
	}
	return lines;
}

/** State of the selected clip against the other version as {title, lines}. */
function selectedChange() {
	const {comparison, clipName, version, otherVersion} = state;
	const entry = comparison.changed.find((change) => change.clip === clipName);
	if (entry) {
		return {title: "Changed", lines: changeLines(entry)};
	}
	if (comparison.added.includes(clipName)) {
		return {title: `Only in v${version}`, lines: []};
	}
	if (comparison.removed.includes(clipName)) {
		return {title: `Only in v${otherVersion}`, lines: []};
	}
	return {title: "Not changed", lines: []};
}

/** Build a titled list of clip names, or null when it is empty. `removed` marks clips this version does not have. */
function buildGroup(title, names, removed = false) {
	if (names.length === 0) {
		return null;
	}
	const buttons = names.map((name) => {
		const dataset = tip(removed ? "removed_row" : "change_row");
		const button = el("button", {className: "row", textContent: name, dataset});
		button.setAttribute("aria-current", String(name === state.clipName));
		if (removed) {
			button.onclick = () => guarded(() => selectRemovedClip(name));
		}
		else {
			button.onclick = () => selectClip(name);
			setMenu(button, () => clipMenu({name}));
		}
		return button;
	});
	return el("section", {}, el("h2", {textContent: `${title} ${names.length}`}), ...buttons);
}

/** Build the content of the tab for a comparison that has arrived. */
function buildComparison() {
	const {comparison, version, otherVersion, clipName} = state;
	const {title, lines} = selectedChange();
	const shapesOnly = comparison.changed.filter((entry) => entry.only_shapes).map((entry) => entry.clip);
	return [
		el(
			"section",
			{className: "change-now"},
			el("h2", {textContent: `${clipName} against v${otherVersion}`}),
			el("b", {textContent: title}),
			...lines.map((line) => el("p", {textContent: line})),
		),
		buildGroup("Changed clips", movedClips()),
		buildGroup("Only shape keys differ", shapesOnly),
		buildGroup(`Only in v${version}`, comparison.added),
		buildGroup(`Only in v${otherVersion}`, comparison.removed, true),
	].filter(Boolean);
}

/** Build the Changes tab. */
export function buildChanges(root) {
	watch(["version", "clipName", "comparison", "otherVersion"], () => {
		if (state.comparison) {
			root.replaceChildren(...buildComparison());
			return;
		}
		const text = state.otherVersion === null ? "Only version" : `Not compared with v${state.otherVersion} yet`;
		root.replaceChildren(el("p", {className: "empty", textContent: text}));
	});
}
