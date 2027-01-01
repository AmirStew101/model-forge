// A button that takes something away for good: its first press only asks, and its second does it.

/**
 * Let a button ask first. While it asks, it says `question` and its description is `tipName`. It asks until it is pressed
 * again, which does `run`, or until Escape or a press on anything else. Returns a function that asks as the first press
 * does.
 */
export function askFirst(button, {question, tipName, run}) {
	const usual = {text: button.textContent, tip: button.dataset.tip};
	/** Ends the asking; null while it does not ask. */
	let stop = null;

	/** Ask. */
	function ask() {
		if (stop) {
			return;
		}
		const ending = new AbortController();
		const watched = {capture: true, signal: ending.signal};
		stop = () => {
			ending.abort();
			stop = null;
			button.classList.remove("confirm");
			button.textContent = usual.text;
			button.dataset.tip = usual.tip;
		};
		button.classList.add("confirm");
		button.textContent = question;
		button.dataset.tip = tipName;

		/** Stop when a press is on something else. */
		const look = (event) => {
			if (!button.contains(event.target)) {
				stop();
			}
		};
		// A press with the keyboard has only a click.
		document.addEventListener("pointerdown", look, watched);
		document.addEventListener("click", look, watched);
		document.addEventListener("keydown", (event) => {
			if (event.key === "Escape") {
				// It answers the question, and does not close the window around it. A button that is gone asks nothing, and
				// leaves the key to the window.
				if (button.isConnected) {
					event.preventDefault();
					event.stopPropagation();
				}
				stop();
			}
		}, watched);
	}

	button.onclick = () => {
		if (stop) {
			stop();
			run();
		}
		else {
			ask();
		}
	};
	return ask;
}
