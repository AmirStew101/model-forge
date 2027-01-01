// Starts the app: builds the parts of the page, opens the place in the address and runs the one drawing loop.

import {takeJob} from "./ai_actions.js";
import {loadModels, loadUsualComparison, openModel, takeCheck} from "./actions.js";
import {keepAddress, readAddress} from "./address.js";
import {stayAlive} from "./alive.js";
import {followAudit, takeAudit} from "./audit.js";
import {followBalance, takeBalance} from "./balance.js";
import {closeWithModel, isDialogOpen} from "./dialogs.js";
import {followFaults} from "./faults.js";
import {followFix} from "./fix_dialog.js";
import {takeSent} from "./game.js";
import {keepHistory, stepEnded} from "./history.js";
import {followJobs} from "./jobs.js";
import {listenForKeys} from "./keys.js";
import {buildLayout} from "./layout.js";
import {buildLeftPanel} from "./left_panel.js";
import {buildMenus} from "./menu.js";
import {buildNoModel} from "./no_model.js";
import {buildPanels} from "./panels.js";
import {followSelection} from "./parts.js";
import {tick} from "./player.js";
import {buildPendingBar} from "./pending_bar.js";
import {dropEditsOnLeave} from "./retime.js";
import {loadSetup, needsSetup} from "./setup.js";
import {showSetup} from "./setup_panel.js";
import {guarded, setState, showError, state} from "./state.js";
import {buildTimeline} from "./timeline.js";
import {buildTips} from "./tips.js";
import {buildTopbar} from "./topbar.js";
import {watchLibrary} from "./update.js";
import {buildUpdateBar} from "./update_bar.js";
import {buildViewport, drawViewport} from "./viewport.js";

/** Open the model in the address, or the first of the library. */
async function openAddress() {
	const models = await loadModels();
	if (models.length === 0) {
		return;
	}

	// An address typed during a drag waits for its end, as every other change of place does.
	await stepEnded();
	const place = readAddress();
	setState({follow: place.follow, parts: place.parts});
	const inLibrary = models.some((model) => model.id === place.model);
	if (inLibrary) {
		await openModel(place.model, place);
	}
	else {
		await openModel(models[0].id);
	}
}

/** Look at what the app needs, which takes a moment, and open the Setup panel when there is something to do. */
async function openSetup() {
	try {
		await loadSetup();
	}
	catch (error) {
		// The bar under the top bar says it already, and nobody asked for Setup here.
		if (!error.isOlderApp) {
			throw error;
		}
	}
	if (needsSetup() && !isDialogOpen()) {
		await showSetup(state.setup);
	}
}

/** Take in the result of a job that has just ended. Returns a promise for when an edit's result is there. */
function onJobEnded(job) {
	if (job.status === "failed") {
		showError(new Error(job.error ?? `${job.title} failed.`));
	}
	if (job.kind === "send") {
		takeSent(job);
	}
	if (job.kind === "check" && job.status === "done") {
		guarded(() => takeCheck(job));
	}
	if (job.model !== state.model?.id) {
		return undefined;
	}

	if (job.kind === "ai" || job.kind === "edit") {
		return guarded(() => takeJob(job));
	}
	if (job.status !== "done") {
		return undefined;
	}
	if (job.kind === "compare") {
		guarded(loadUsualComparison);
	}
	else if (job.kind === "physics") {
		guarded(() => takeBalance(job));
	}
	else if (job.kind === "audit") {
		guarded(takeAudit);
	}
	return undefined;
}

/** Run the drawing loop. `now` and `before` are in milliseconds. */
function loop(now, before) {
	tick((now - before) / 1000);
	drawViewport();
	requestAnimationFrame((next) => loop(next, now));
}

buildTopbar(document.getElementById("topbar"));
buildUpdateBar(document.getElementById("update"));
buildPendingBar(document.getElementById("pending"));
buildLeftPanel(document.getElementById("clips"));
buildTimeline(document.getElementById("timeline"));
buildPanels(document.getElementById("panels"));
buildLayout();
buildTips();
buildMenus();
dropEditsOnLeave();
followSelection();
keepHistory();
closeWithModel();
followBalance();
followAudit();
followFaults();
followFix();
listenForKeys();
keepAddress();

// The rest of the page still works without a 3D view, so a missing WebGL only costs the view.
try {
	buildViewport(document.getElementById("viewport"));
	requestAnimationFrame((now) => loop(now, now));
}
catch (error) {
	console.error(error);
	showError(new Error("The 3D view could not start."));
}
buildNoModel();

stayAlive();
watchLibrary();
addEventListener("hashchange", () => guarded(openAddress));
guarded(openAddress);
guarded(openSetup);
followJobs(onJobEnded);
