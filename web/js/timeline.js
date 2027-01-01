// The timeline under the view: beats, hit windows, faults and notes, which can be dragged while retiming.
// Everything on it is placed in percent of its width, so it only has to be drawn again when its content changes.

import {balanceOf, troubledSpans} from "./balance.js";
import {el, formatFrames, formatSeconds, tip} from "./dom.js";
import {pickFault} from "./faults.js";
import {beginStep, endStep} from "./history.js";
import {setMenu} from "./menu.js";
import {beatMenu, faultMenu, timelineMenu} from "./menus.js";
import {faultMeasure} from "./panel_faults.js";
import {seekFrame} from "./player.js";
import {grab, gripPoints, isMovable, isRetiming, letGo, moveGrabbed, previewClip} from "./retime.js";
import {buildSelectionBar} from "./selection_bar.js";
import {clipFaults, clipNotes, lastFrame, ownClip, setState, shownClip, state, toClockFrame, watch} from "./state.js";
import {buildTransport} from "./transport.js";

/** Frame distances the ruler may use between two numbers. */
const RULER_STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500];

/** Least room for one ruler number, in pixels. */
const RULER_SPACING = 44;

/** Height of a row of beat labels, and the guessed size of their text, in pixels. */
const LABEL_HEIGHT = 14;
const LABEL_LETTER_WIDTH = 6;
const LABEL_MAX_WIDTH = 170;

/** How far the pointer may move on a fault's bar for the press to still pick it, in pixels. */
const CLICK_REACH = 3;

/** Rows for faults that overlap in time. */
const FAULT_ROWS = 3;

/** Room after the clip's end while retiming, as a part of the clip and in frames at least. */
const HEADROOM = 0.12;
const LEAST_HEADROOM = 4;

/** Frames across the timeline while something is dragged, so the frames under the pointer hold still, or null. */
let heldSpan = null;

/** Frames across the whole timeline: the clip, and while retiming some room to drag its end into. */
function span() {
	const last = lastFrame();
	if (heldSpan !== null) {
		return Math.max(heldSpan, last);
	}
	return isRetiming() ? last + Math.max(LEAST_HEADROOM, Math.round(last * HEADROOM)) : last;
}

/** Position of a frame along the timeline, as a CSS percentage. */
function at(frame) {
	return `${(100 * frame) / span()}%`;
}

/** Style that covers a span of frames. */
function across(first, last) {
	return {left: at(first), width: `${(100 * (last - first)) / span()}%`};
}

/**
 * Give each item the first row that is free at its start. `spanOf` returns [start, end] of an item in any unit.
 * Returns row numbers in the items' order, or -1 where all rows are taken.
 */
function assignRows(items, rowCount, spanOf) {
	const ends = new Array(rowCount).fill(-Infinity);
	return items.map((item) => {
		const [start, end] = spanOf(item);
		const row = ends.findIndex((rowEnd) => rowEnd <= start);
		if (row !== -1) {
			ends[row] = end;
		}
		return row;
	});
}

/** Build the frame numbers and their lines. */
function buildRuler(width) {
	const last = span();
	const fits = (step) => (last / step) * RULER_SPACING <= width;
	const step = RULER_STEPS.find(fits) ?? RULER_STEPS.at(-1);
	const marks = [];
	for (let frame = 0; frame <= last; frame += step) {
		marks.push(el("span", {className: "ruler-mark", style: {left: at(frame)}, textContent: frame}));
	}
	return marks;
}

/** Build the beats: a tick each, and its label where a row has room. The rest show theirs on hover. */
function buildBeats(clip, width, height) {
	const beats = [...clip.beats].sort((first, second) => first.frame - second.frame);
	const labels = beats.map((beat) => beat.label.replaceAll("_", " "));
	const pixels = (frame) => (frame / span()) * width;
	const labelWidth = (index) => Math.min(LABEL_MAX_WIDTH, labels[index].length * LABEL_LETTER_WIDTH + 12);
	const rowCount = Math.max(1, Math.floor(height / LABEL_HEIGHT));
	const rows = assignRows([...beats.keys()], rowCount, (index) => {
		const start = pixels(beats[index].frame);
		// A label near the right end is drawn leftwards, so it takes the room before its tick.
		const flipped = start + labelWidth(index) > width;
		return flipped ? [start - labelWidth(index), start + 4] : [start, start + labelWidth(index)];
	});

	return beats.map((beat, index) => {
		const lead = `${labels[index]}\nFrame ${formatFrames(beat.frame)}, ${formatSeconds(beat.time)}`;
		const dataset = tip(beat.type, lead);
		const tick = el("div", {className: `beat ${beat.type}`, style: {left: at(beat.frame)}, dataset});
		setMenu(tick, () => beatMenu(beat));
		if (isRetiming() && isMovable(beat.source)) {
			tick.dataset.from = beat.source;
			tick.classList.toggle("selected", beat.source === state.selected);
		}
		if (rows[index] !== -1) {
			const flipped = pixels(beat.frame) + labelWidth(index) > width;
			const label = el("span", {textContent: labels[index], style: {top: `${rows[index] * LABEL_HEIGHT}px`}});
			label.classList.toggle("flipped", flipped);
			tick.append(label);
		}
		return tick;
	});
}

/** Build the bars of the frames that can hit. */
function buildHits(clip) {
	return clip.hit_windows.map(([first, last]) => {
		const dataset = tip("hit_bar", `Frames ${formatFrames(first, last)}`);
		return el("div", {className: "hit-bar", style: across(first, last), dataset});
	});
}

/** Build the band of the frames on which the body is not held up. */
function buildBand(result) {
	return troubledSpans(result).map(({first, last, level}) => {
		const [from, to] = [first, last].map(toClockFrame);
		const dataset = tip(`balance_${level}`, `Frames ${formatFrames(first, last)}`);
		return el("div", {className: `band-span ${level}`, style: across(from, to), dataset});
	});
}

/** Build the fault bars, with overlapping ones in rows of their own. */
function buildFaultBars() {
	const placed = clipFaults().filter((fault) => fault.frames !== null);
	const faults = placed.sort((first, second) => first.frames[0] - second.frames[0]);
	const rows = assignRows(faults, FAULT_ROWS, ({frames: [first, last]}) => [first, Math.max(last, first + 1)]);
	return faults.map((fault, index) => {
		const [first, last] = fault.frames.map(toClockFrame);
		const measure = faultMeasure(fault);
		const lines = [`${fault.check}, frames ${formatFrames(...fault.frames)}`, fault.text, measure];
		// Faults beyond the last row share it rather than disappear.
		const row = rows[index] === -1 ? FAULT_ROWS - 1 : rows[index];
		const style = {...across(first, last), top: `${row * 6}px`};
		const bar = el("div", {className: "fault-bar", style, dataset: tip("fault_bar", lines.filter(Boolean).join("\n"))});
		bar.dataset.fault = fault.id;
		bar.classList.toggle("picked", fault.id === state.faultId);
		setMenu(bar, () => faultMenu(fault));
		return bar;
	});
}

/** Build the note pins. A note on a range also gets a line over its frames. */
function buildPins() {
	const placed = clipNotes().filter((note) => note.frame_start !== null);
	return placed.map((note) => {
		const [first, last] = [note.frame_start, note.frame_end ?? note.frame_start].map(toClockFrame);
		return el("div", {className: `pin ${note.status}`, style: across(first, last), dataset: tip("note_pin", note.text)});
	});
}

/** Build what can be dragged besides the beats: the clip's end, points between beats and the edges of the range. */
function buildGrips() {
	if (!isRetiming()) {
		return [];
	}
	const points = gripPoints().map(([from, to]) => {
		const dataset = {from, ...tip(from === ownClip().frames ? "clip_end" : "held_point")};
		const grip = el("div", {className: "grip", style: {left: at(to)}, dataset});
		grip.classList.toggle("selected", from === state.selected);
		return grip;
	});
	const edges = (state.range ?? []).map((frame, edge) => {
		const dataset = {edge, ...tip("section_edge")};
		return el("div", {className: "grip edge", style: {left: at(frame)}, dataset, hidden: frame === 0});
	});
	return [...points, ...edges];
}

/** Read what a beat or grip takes hold of, in the form grab takes. */
function readGrip({dataset}) {
	return dataset.edge === undefined ? {from: Number(dataset.from)} : {edge: Number(dataset.edge)};
}

/**
 * Let the pointer seek by click and drag, pick a range of frames with Shift held, and move beats while retiming.
 * `redraw` draws the lanes again once a move has ended.
 */
function listenForPointer(track, redraw) {
	/** The beat or grip being moved as {grabbed, x}, with the pointer's first place in pixels, or null. */
	let move = null;

	/** The fault under a press that may yet pick it, with the pointer's first place in pixels, or null. */
	let pressed = null;

	/** Frame the range started on, or null while seeking. */
	let rangeStart = null;

	/** Frame under the pointer, kept inside the clip. */
	function frameUnder(event) {
		const box = track.getBoundingClientRect();
		const part = (event.clientX - box.left) / box.width;
		return Math.min(lastFrame(), Math.max(0, Math.round(part * span())));
	}

	/** Seek to the pointer, and stretch the range to it when one is being picked. */
	function follow(event) {
		const frame = frameUnder(event);
		seekFrame(frame);
		if (rangeStart !== null) {
			setState({range: [Math.min(rangeStart, frame), Math.max(rangeStart, frame)]});
		}
	}

	setMenu(track, (event) => (shownClip() ? timelineMenu(frameUnder(event)) : null));
	track.onpointerdown = (event) => {
		if (event.button !== 0 || !shownClip()) {
			return;
		}
		event.preventDefault();
		track.setPointerCapture(event.pointerId);
		const grip = event.shiftKey ? null : event.target.closest("[data-from], [data-edge]");
		if (grip && isRetiming()) {
			heldSpan = span();
			// A cursor left in a text box would keep the keys that move and undo the beat.
			document.activeElement.blur();
			beginStep();
			move = {grabbed: grab(readGrip(grip)), x: event.clientX};
			return;
		}
		setState({playing: false, selected: null});
		rangeStart = event.shiftKey ? frameUnder(event) : null;
		const bar = event.shiftKey ? null : event.target.closest("[data-fault]");
		pressed = bar && {id: bar.dataset.fault, x: event.clientX};
		follow(event);
	};
	track.onpointermove = (event) => {
		if (!track.hasPointerCapture(event.pointerId)) {
			return;
		}
		if (pressed && Math.abs(event.clientX - pressed.x) > CLICK_REACH) {
			// It has become a drag along the clip.
			pressed = null;
		}
		if (move === null) {
			follow(event);
		}
		else if (move.grabbed && isRetiming()) {
			const distance = Math.round(((event.clientX - move.x) / track.clientWidth) * heldSpan);
			moveGrabbed(move.grabbed, distance, event.altKey);
		}
	};
	track.onlostpointercapture = () => {
		const fault = clipFaults().find(({id}) => id === pressed?.id);
		pressed = null;
		if (fault) {
			pickFault(fault);
		}
		if (move !== null) {
			move = null;
			heldSpan = null;
			letGo();
			endStep();
			redraw();
		}
	};
}

/** Build the timeline and keep it up to date. */
export function buildTimeline(root) {
	const ruler = el("div", {className: "lane ruler", dataset: tip("timeline")});
	const beats = el("div", {className: "lane beats"});
	const hits = el("div", {className: "lane hits"});
	const band = el("div", {className: "lane band", hidden: true, dataset: tip("balance_band")});
	const faults = el("div", {className: "lane faults"});
	const pins = el("div", {className: "lane pins"});
	const range = el("div", {className: "range", hidden: true, dataset: tip("section")});
	const playhead = el("div", {className: "playhead"});
	const pastEnd = el("div", {className: "past-end", dataset: tip("past_end")});
	const grips = el("div", {className: "grips"});
	const track = el("div", {className: "track"}, pastEnd, range, ruler, beats, hits, band, faults, pins, grips, playhead);

	/** Whether the lanes were last drawn with beats that can be dragged. */
	let drawnMovable = false;

	/** Move the playhead line. */
	function drawPlayhead() {
		playhead.style.left = at(Math.min(lastFrame(), state.time * state.fps));
	}

	/** Mark the picked range. */
	function drawRange() {
		range.hidden = state.range === null;
		if (state.range) {
			Object.assign(range.style, across(...state.range));
		}
		grips.replaceChildren(...buildGrips());
	}

	/** Draw all lanes of the selected clip again. */
	function drawLanes() {
		const clip = previewClip();
		const width = track.clientWidth;
		track.classList.toggle("no-clip", clip === undefined);
		if (!clip || width === 0) {
			return;
		}
		ruler.replaceChildren(...buildRuler(width));
		// The band comes first, because the beats get the height it leaves.
		const result = state.balance ? balanceOf(state.version) : null;
		band.hidden = !result?.ran;
		band.replaceChildren(...(result?.ran ? buildBand(result) : []));
		beats.replaceChildren(...buildBeats(clip, width, beats.clientHeight));
		hits.replaceChildren(...buildHits(clip));
		faults.replaceChildren(...buildFaultBars());
		pins.replaceChildren(...buildPins());
		// There is time after this clip's end beside a longer one, and as room to drag into while retiming.
		pastEnd.hidden = clip.frames >= span();
		drawnMovable = isRetiming();
		track.classList.toggle("retiming", drawnMovable);
		pastEnd.style.left = at(clip.frames);
		drawPlayhead();
		drawRange();
	}

	root.append(buildSelectionBar(), buildTransport(), el("div", {className: "track-frame"}, track));
	listenForPointer(track, drawLanes);
	watch(
		["clips", "otherClips", "clipName", "faults", "faultId", "notes", "retime", "selected", "balance", "physics"],
		drawLanes,
	);
	// The jobs change with every poll, but the lanes only when dragging is allowed or no longer allowed.
	watch(["model", "retiming", "jobs", "pending", "applying", "pose"], () => {
		if (drawnMovable !== isRetiming()) {
			drawLanes();
		}
	});
	watch(["range"], drawRange);
	watch(["time"], drawPlayhead);
	// How many numbers and labels fit depends on the size.
	new ResizeObserver(drawLanes).observe(track);
}
