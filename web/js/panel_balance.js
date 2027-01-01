// The Balance tab: how the body is held at the frame showing, and what is worth a look in this clip.

import {balanceOf, describeBalance, measureBalance} from "./balance.js";
import {el, formatFrames, jobTime, setOff, tip} from "./dom.js";
import {setMenu} from "./menu.js";
import {findingMenu} from "./menus.js";
import {jobOf, measureReason} from "./off.js";
import {seekClipFrame} from "./player.js";
import {afterPress} from "./redraw.js";
import {currentFrame, guarded, setState, state, toSourceFrame, watch} from "./state.js";
import {TIPS} from "./tips_text.js";

/** Build one finding, which goes to its first frame when pressed. */
function buildFinding(finding) {
	const name = el("b", {textContent: TIPS[finding.kind].name});
	const row = el(
		"button",
		{className: `row finding-row ${finding.kind}`, dataset: tip("balance_finding")},
		el("span", {className: "row-head"}, name, `Frames ${formatFrames(...finding.frames)}`),
		el("span", {textContent: finding.text}),
	);
	row.onclick = () => seekClipFrame(finding.frames[0]);
	setMenu(row, () => findingMenu(finding));
	return row;
}

/** Write a share of the whole weight. */
const percent = (share) => `${Math.round(share * 100)}%`;

/** Say how the measuring was done, as [description, value] pairs. */
function methodFacts({mass, travel_added: travelAdded}) {
	const shares = Object.entries(mass.regions).map(([name, share]) => `${name} ${percent(share)}`);
	const facts = [["balance_mass", `${shares.join(", ")} (by ${mass.method})`]];
	const weighed = (mass.props ?? []).map(({name, share}) => `${name} ${percent(share)}`);
	if (weighed.length > 0) {
		facts.push(["balance_props", weighed.join(", ")]);
	}
	if (mass.props_not_weighed?.length > 0) {
		facts.push(["balance_props_missing", mass.props_not_weighed.join(", ")]);
	}
	return [...facts, ["balance_travel", travelAdded ? "Counted" : "None known"]];
}

/** Build the Balance tab. */
export function buildBalance(root) {
	/** Build a button named after its description. */
	const button = (name, className = "") => el("button", {className, textContent: TIPS[name].name, dataset: tip(name)});
	const now = el("p", {className: "balance-now", dataset: tip("balance_now")});
	const measure = button("balance_measure", "primary");
	const measureAll = button("balance_measure_all");
	const show = button("balance_show");
	const body = el("div");
	root.append(now, el("div", {className: "tab-buttons"}, measure, measureAll, show), body);
	measure.onclick = () => guarded(() => measureBalance([state.clipName]));
	measureAll.onclick = () => guarded(() => measureBalance());
	show.onclick = () => setState({balance: true});

	/** Say how the body is held at the frame showing. */
	function drawNow() {
		if (state.tab !== "balance") {
			return;
		}
		const result = balanceOf(state.version);
		if (result?.ran) {
			now.textContent = describeBalance(result, toSourceFrame(currentFrame()));
		}
		else {
			now.textContent = result ? result.problem ?? "Not measured yet" : "";
		}
		now.classList.toggle("problem", Boolean(result?.problem));
	}

	/** Draw the findings again. */
	function draw() {
		const result = balanceOf(state.version);
		setOff(measure, measureReason());
		setOff(measureAll, measureReason());
		const job = jobOf("physics");
		measure.textContent = job?.status === "running" ? `Measuring ${jobTime(job)}` : TIPS.balance_measure.name;
		show.hidden = state.balance || !result?.ran;
		body.replaceChildren();
		if (result?.ran) {
			body.append(...result.findings.map(buildFinding));
			if (result.findings.length === 0) {
				body.append(el("p", {className: "empty", textContent: "Nothing stands out"}));
			}
			const facts = methodFacts(result).flatMap(([name, value]) => [
				el("dt", {textContent: TIPS[name].name, dataset: tip(name)}),
				el("dd", {textContent: value}),
			]);
			body.append(el("dl", {}, ...facts));
		}
		drawNow();
	}

	watch(["physics", "clipName", "version", "model", "balance", "jobs", "tab"], () => afterPress(draw));
	watch(["time", "retime"], drawNow);
	draw();
}
