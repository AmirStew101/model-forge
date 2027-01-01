// The one clock of the app: play, pause, step and seek. Both views and the timeline follow state.time.

import {currentFrame, lastFrame, setState, state, toClockFrame} from "./state.js";

/** Longest step of the clock in seconds, so a stalled page does not jump ahead when it wakes up. */
const LONGEST_TICK = 0.1;

/** Length of the shared clock in seconds. */
function lastTime() {
	return lastFrame() / state.fps;
}

/** Move the clock on by `seconds` of real time. Called once per drawn frame. */
export function tick(seconds) {
	if (!state.playing) {
		return;
	}

	const end = lastTime();
	const time = state.time + Math.min(seconds, LONGEST_TICK) * state.speed;
	if (time < end) {
		setState({time});
	}
	else if (state.loop) {
		setState({time: time % end});
	}
	else {
		setState({time: end, playing: false});
	}
}

/** Start or pause. Starting at the very end plays from the beginning. */
export function togglePlay() {
	if (state.playing) {
		setState({playing: false});
		return;
	}
	if (!state.clipName) {
		return;
	}
	if (state.time >= lastTime() - 0.0001) {
		setState({time: 0});
	}
	setState({playing: true});
}

/** Go to a whole frame, kept inside the clip. Playback carries on from there if it was running. */
export function seekFrame(frame) {
	const inside = Math.min(lastFrame(), Math.max(0, Math.round(frame)));
	setState({time: inside / state.fps});
}

/** Go to a frame of the version's own clip, wherever a new timing has put it. */
export function seekClipFrame(frame) {
	seekFrame(toClockFrame(frame));
}

/** The time at which a frame of the version's own clip plays, which may lie between two frames, as a check measures it. */
export function timeOfClipFrame(frame) {
	return Math.min(lastFrame(), Math.max(0, toClockFrame(frame))) / state.fps;
}

/** Pause and move by whole frames. */
export function step(frames) {
	setState({playing: false});
	seekFrame(currentFrame() + frames);
}
