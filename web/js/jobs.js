// Follows the background jobs. Asks the server only while one is queued or running.

import {listJobs} from "./api.js";
import {isActive, setState, showError, state} from "./state.js";

const POLL_MILLISECONDS = 2000;

/** Handle of the next poll, or null when nothing is being followed. */
let timer = null;

/**
 * Jobs started from this page that have not been seen to end. A short one can be over before the first look, which would
 * otherwise miss it.
 */
const started = new Set();

/** What waits for a job to end, by job id. */
const waiting = new Map();

/** Called with each job that has just ended, set by followJobs. */
let onJobEnded = () => {};

/** Set what happens when a job ends, then look at the jobs once. */
export function followJobs(jobEnded) {
	onJobEnded = jobEnded;
	return pollJobs();
}

/** Follow a job that was just started. */
export function followJob(jobId) {
	started.add(jobId);
	return pollJobs();
}

/** Follow a job that was just started until it has ended. Returns the ended job. */
export function waitForJob(jobId) {
	const ended = new Promise((resolve) => {
		waiting.set(jobId, resolve);
	});
	followJob(jobId);
	return ended;
}

/** Read the jobs now, report the ones that ended since the last look, and ask again later while any is active. */
export async function pollJobs() {
	clearTimeout(timer);
	timer = null;

	let jobs;
	try {
		jobs = await listJobs();
	}
	catch (error) {
		// An app that was asked to restart is away for a moment, and the bar says so.
		if (state.update !== "waiting" && state.update !== "restarting") {
			showError(error);
		}
		// Work may still be running, so keep looking until the server answers again.
		if (state.jobs.some(isActive) || started.size > 0) {
			timer = setTimeout(pollJobs, POLL_MILLISECONDS);
		}
		return;
	}

	const activeBefore = new Set(state.jobs.filter(isActive).map((job) => job.id));
	setState({jobs});
	if (jobs.some(isActive)) {
		clearTimeout(timer);
		timer = setTimeout(pollJobs, POLL_MILLISECONDS);
	}
	for (const job of jobs) {
		if ((activeBefore.has(job.id) || started.has(job.id)) && !isActive(job)) {
			started.delete(job.id);
			onJobEnded(job);
			waiting.get(job.id)?.(job);
			waiting.delete(job.id);
		}
	}
}
