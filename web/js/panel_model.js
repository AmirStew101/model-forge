// The Model tab: what the audit measured, the limits it measures against, and the notes about the model itself.

import {runAudit} from "./audit.js";
import {el, setOff, setPressed, tip} from "./dom.js";
import {buildLimits} from "./limits.js";
import {setMenu} from "./menu.js";
import {auditMenu} from "./menus.js";
import {auditReason} from "./off.js";
import {buildNoteList} from "./panel_notes.js";
import {showSettings} from "./settings_dialog.js";
import {afterPress} from "./redraw.js";
import {guarded, setState, state, watch} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Write a number with separators, such as 197,190. */
const count = (number) => number.toLocaleString();

/** Build a list out of [description, value] pairs. */
function buildFacts(facts) {
	const cells = facts.flatMap(([name, value]) => [
		el("dt", {textContent: TIPS[name].name, dataset: tip(name)}),
		el("dd", {textContent: value}),
	]);
	return el("dl", {}, ...cells);
}

/** Color a mesh in the view, or take its color away when it has it already. */
function toggleTint(name) {
	setState({tintMesh: state.tintMesh === name ? null : name});
}

/** Build one finding. One about a mesh colors it in the view when pressed. */
function buildFinding(finding) {
	const isMesh = state.audit.meshes.some((mesh) => mesh.name === finding.where);
	const row = el(
		"button",
		{className: `row audit-row ${finding.level}`, dataset: tip(finding.level === "fail" ? "audit_fail" : "audit_warn")},
		el("b", {textContent: finding.where}),
		el("span", {textContent: finding.text}),
	);
	setPressed(row, isMesh && state.tintMesh === finding.where);
	if (isMesh) {
		row.onclick = () => toggleTint(finding.where);
	}
	setMenu(row, () => auditMenu(finding, isMesh));
	return row;
}

/** Say what is not right about a mesh, in a few words; empty when nothing is. */
function meshTroubles(mesh) {
	const counts = [
		[mesh.ngons, "faces with more than four corners"],
		[mesh.loose_vertices, "loose points"],
		[mesh.non_manifold_edges, "open edges"],
		[mesh.flipped_faces, "flipped faces"],
	];
	const words = counts.filter(([number]) => number > 0).map(([number, what]) => `${count(number)} ${what}`);
	return mesh.has_uv ? words : [...words, "no UV map"];
}

/** Build the numbers of one mesh. Pressing it colors the mesh in the view. */
function buildMesh(mesh) {
	const pieces = mesh.islands === 1 ? "1 piece" : `${count(mesh.islands)} pieces`;
	const row = el(
		"button",
		{className: "row mesh-row", dataset: tip("audit_mesh", mesh.name)},
		el("b", {textContent: mesh.name}),
		el("span", {className: "dim", textContent: `${count(mesh.triangles)} triangles, ${pieces}`}),
		...meshTroubles(mesh).map((text) => el("span", {className: "dim", textContent: text})),
	);
	setPressed(row, state.tintMesh === mesh.name);
	row.onclick = () => toggleTint(mesh.name);
	return row;
}

/** Facts about the whole model as [description, value] pairs. */
function modelFacts(audit) {
	const meters = audit.size.map((length) => length.toFixed(2)).join(" × ");
	const triangles = audit.meshes.reduce((sum, mesh) => sum + mesh.triangles, 0);
	const facts = [["audit_size", `${meters} m`], ["audit_triangles", count(triangles)]];
	if (audit.skeleton) {
		facts.push(["audit_bones", `${audit.skeleton.bones}, ${audit.skeleton.deform_bones} of them move the skin`]);
	}
	if (audit.skin) {
		facts.push(["audit_influences", audit.skin.max_influences]);
		facts.push(["audit_unweighted", count(audit.skin.unweighted_vertices)]);
	}
	const shapes = Object.entries(audit.shape_keys ?? {}).map(([name, number]) => `${name} ${number}`);
	if (shapes.length > 0) {
		facts.push(["audit_shapes", shapes.join(", ")]);
	}
	if (audit.left_out.length > 0) {
		facts.push(["audit_left_out", audit.left_out.join(", ")]);
	}
	facts.push(["audit_source", audit.measured_on === "blend" ? "The Blender file" : "The GLB"]);
	return facts;
}

/** Build everything the audit found. */
function buildAudit(audit) {
	const textures = audit.textures.map((texture) => (
		el("p", {className: "dim", textContent: `${texture.name}: ${texture.width} × ${texture.height}`})
	));
	const nothing = el("p", {className: "empty", textContent: "Nothing wrong found"});
	const findings = audit.findings.length > 0 ? audit.findings.map(buildFinding) : [nothing];
	return [
		el("section", {}, ...findings),
		buildFacts(modelFacts(audit)),
		el("section", {}, el("h2", {textContent: `Meshes ${audit.meshes.length}`}), ...audit.meshes.map(buildMesh)),
		el("section", {}, el("h2", {textContent: `Textures ${audit.textures.length}`}), ...textures),
	];
}

/** Build the limits, and the way to the test poses. */
function buildLimitSection() {
	const {rows, refresh} = buildLimits();
	const poses = el("button", {textContent: TIPS.poses_open.name, dataset: tip("poses_open"), onclick: () => showSettings("model")});
	watch(["model"], refresh);
	return el("section", {className: "limits"}, el("h2", {textContent: "Limits"}), ...rows, poses);
}

/** Build the Model tab. */
export function buildModelTab(root) {
	const run = el("button", {className: "primary", textContent: TIPS.audit.name, dataset: tip("audit")});
	const status = el("span", {className: "dim"});
	const found = el("div");
	const notes = el("section", {}, el("h2", {textContent: "Notes on the model"}));
	run.onclick = () => guarded(runAudit);
	buildNoteList(notes, true);
	root.append(el("div", {className: "tab-buttons"}, run, status), found, notes, buildLimitSection());

	/** Draw what is known of the audit. */
	function draw() {
		const {audit} = state;
		setOff(run, auditReason());
		status.textContent = audit && !audit.ran ? audit.problem ?? "Not measured yet" : "";
		status.classList.toggle("problem", Boolean(audit?.problem));
		found.replaceChildren(...(audit?.ran ? buildAudit(audit) : []));
	}

	// The jobs change every few seconds while one runs, also under a press.
	watch(["audit", "tintMesh", "model", "jobs", "setup"], () => afterPress(draw));
	draw();
}
