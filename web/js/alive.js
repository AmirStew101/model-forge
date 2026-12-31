// The one stream that ties the window and the app together: while it is open the app knows that its window is there, and
// the app says on it when it ends.

import {el} from "./dom.js";
import {guarded} from "./state.js";
import {readVersion} from "./update.js";

/** The open stream. It is kept here because a stream nobody holds may be cleaned up and closed. */
let stream = null;

/** How long a window that may be closed takes to go, in milliseconds. */
const CLOSING = 500;

/**
 * Close the window, because the app has ended for good; before a restart it does not say so. A browser may not allow that,
 * and then the page says it is over.
 */
function closeWindow() {
	stream.close();
	window.close();
	setTimeout(() => {
		document.body.replaceChildren(el("p", {className: "ended", textContent: "Model Forge has ended. You can close this window."}));
	}, CLOSING);
}

/**
 * Open the stream, for as long as the page lives. The browser opens it again by itself after the app was started anew,
 * and each time the page looks whether it still fits the app. An app without this address refuses it.
 */
export function stayAlive() {
	if (stream) {
		return;
	}
	let isFirst = true;
	stream = new EventSource("/api/alive");
	stream.addEventListener("ending", closeWindow);
	stream.addEventListener("open", () => {
		if (!isFirst) {
			guarded(readVersion);
		}
		isFirst = false;
	});
	guarded(readVersion);
}
