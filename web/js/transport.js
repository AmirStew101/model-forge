// The row over the timeline: play, step, speed and loop, the frame readout, and the edits made by hand.

import {cancelJob} from "./ai_actions.js";
import {el, formatSeconds, setOff, setPressed, setTipLead, tip, workText} from "./dom.js";
import {clipReason, poseReason, retimeReason} from "./off.js";
import {step, togglePlay} from "./player.js";
import {applyPose, describePose, discardPose, isPosing} from "./pose.js";
import {applyRetime, describeRetime, discardRetime, isRetiming, previewClip} from "./retime.js";
import {
	activePose,
	activeRetime,
	currentFrame,
	guarded,
	isHeld,
	lastFrame,
	modelJob,
	setState,
	state,
	watch,
} from "./state.js";
import {OFF, TIPS} from "./tips_text.js";

/** Each speed with its description. */
const SPEEDS = [[1, "speed_full"], [0.5, "speed_half"], [0.25, "speed_quarter"]];

/** The two edits made by hand: what is waiting to be applied, how to say it, apply it and drop it. */
const EDITS = [
	{active: activeRetime, describe: describeRetime, apply: applyRetime, discard: discardRetime},
	{active: activePose, describe: describePose, apply: applyPose, discard: discardPose},
];

/** Build the switches for editing by hand with Apply and Discard, or the running edit with its time and Cancel. */
function buildEdits() {
	const retime = el("button", {textContent: TIPS.retime.name, dataset: tip("retime")});
	const pose = el("button", {textContent: TIPS.pose.name, dataset: tip("pose")});
	const apply = el("button", {className: "primary", textContent: "Apply", dataset: tip("edit_apply")});
	const discard = el("button", {textContent: "Discard", dataset: tip("edit_discard")});
	const working = el("span", {className: "ai-working", dataset: tip("edit_working")});
	const cancel = el("button", {className: "quiet", textContent: "Cancel", dataset: tip("edit_cancel")});
	const summary = el("span", {className: "edit-summary", dataset: tip("edit_summary")});

	/** The edit that waits to be applied, or undefined. There is never more than one. */
	const waiting = () => EDITS.find((edit) => edit.active());

	/** Show what can be done by hand now. */
	function draw() {
		const job = modelJob();
		const running = job?.kind === "edit" ? job : null;
		const edit = waiting();
		const text = running?.summary ?? edit?.describe() ?? "";
		setOff(retime, retimeReason());
		setPressed(retime, isRetiming());
		setOff(pose, poseReason());
		setPressed(pose, isPosing());
		apply.hidden = edit === undefined || isHeld();
		discard.hidden = apply.hidden;
		working.hidden = running === null;
		working.textContent = running ? workText(running) : "";
		cancel.hidden = running === null;
		summary.textContent = text;
		setTipLead(summary, text);
	}

	retime.onclick = () => setState({retiming: !state.retiming, selected: null});
	pose.onclick = () => setState({posing: !state.posing});
	discard.onclick = () => waiting().discard();
	apply.onclick = async () => {
		setOff(apply, OFF.busy);
		setState({message: null});
		await guarded(waiting().apply);
		setOff(apply, null);
	};
	cancel.onclick = () => guarded(() => cancelJob(modelJob()));
	watch(
		["model", "version", "clips", "clipName", "retiming", "retime", "posing", "pose", "parts", "rig", "jobs", "pending"],
		draw,
	);
	draw();
	return el("div", {className: "edits"}, retime, pose, apply, discard, working, cancel, summary);
}

/** Build the row. Returns the element. */
export function buildTransport() {
	const play = el("button", {className: "play", dataset: tip("play")});
	const back = el("button", {textContent: "◂|", "aria-label": "Previous frame", dataset: tip("step_back")});
	const forward = el("button", {textContent: "|▸", "aria-label": "Next frame", dataset: tip("step_forward")});
	const loop = el("button", {textContent: "Loop", dataset: tip("loop")});
	const speeds = SPEEDS.map(([speed, name]) => {
		const button = el("button", {textContent: TIPS[name].name, dataset: tip(name)});
		button.onclick = () => setState({speed});
		return button;
	});
	const readout = el("output", {className: "readout", dataset: tip("readout")});
	const firstHit = el("span", {className: "first-hit", dataset: tip("first_hit")});

	/** Write the frame and time the clock is on. */
	function drawReadout() {
		const last = lastFrame();
		const frame = currentFrame();
		const times = `${formatSeconds(frame / state.fps)} / ${formatSeconds(last / state.fps)}`;
		readout.textContent = state.clipName === null ? "" : `Frame ${frame} / ${last}   ${times}`;
	}

	/** Turn the play buttons off while there is nothing to play. */
	function drawOff() {
		[play, back, forward].forEach((button) => setOff(button, clipReason()));
	}

	/** Mark which of the switches are on. */
	function drawSwitches() {
		play.textContent = state.playing ? "Pause" : "Play";
		setPressed(loop, state.loop);
		speeds.forEach((button, index) => setPressed(button, SPEEDS[index][0] === state.speed));
	}

	play.onclick = togglePlay;
	back.onclick = () => step(-1);
	forward.onclick = () => step(1);
	loop.onclick = () => setState({loop: !state.loop});
	watch(["playing", "loop", "speed"], drawSwitches);
	watch(["model", "clipName"], drawOff);
	drawOff();
	watch(["time", "clips", "otherClips", "clipName", "retime"], drawReadout);
	watch(["clips", "otherClips", "clipName", "retime"], () => {
		const hit = previewClip()?.first_hit ?? null;
		firstHit.textContent = hit === null ? "" : `First hit ${formatSeconds(hit)}`;
	});
	drawSwitches();
	return el(
		"div",
		{className: "transport"},
		play,
		el("div", {className: "segments"}, back, forward),
		el("div", {className: "segments", role: "group", "aria-label": "Speed"}, ...speeds),
		loop,
		readout,
		firstHit,
		buildEdits(),
	);
}
