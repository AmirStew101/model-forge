// The line that says which version of the app is running. It is in Settings and in Help.

import {getVersion} from "./api.js";
import {el, tip} from "./dom.js";

/** What the app answered, asked once: a page from before a restart is loaded again anyway. */
let asked = null;

/** Build the line. It stays empty for an older app, which does not say its version. */
export function buildVersionLine() {
	const line = el("p", {className: "dim app-version", dataset: tip("app_version")});
	asked ??= getVersion().catch(() => null);
	asked.then((version) => {
		line.textContent = version?.app ? `Version ${version.app}` : "";
	});
	return line;
}
