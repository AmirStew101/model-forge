// What the page keeps in this browser: its own settings, and a few choices for each model.

/** Names of the entries in localStorage: {<model id>: {playerDistance, propModes}}, and the page's settings as DEFAULT_PAGE. */
const MODELS_KEY = "model-forge";
const PAGE_KEY = "model-forge/page";

/** The page's settings until they are changed. Sizes are in pixels, distances in meters, the delay in seconds. */
export const DEFAULT_PAGE = {
	left: 270,
	right: 300,
	bottom: 236,
	foldLeft: false,
	foldRight: false,
	eyeHeight: 1.6,
	playerDistance: 3,
	grid: true,
	/** Lightness of the background from 0 to 100. */
	shade: 31,
	hoverDelay: 0.7,
	/** The tab of Settings used last. */
	settingsTab: "programs",
	/** Where floating panels were put, by name, as {x, y} from 0 to 1. */
	floating: {},
};

/** Read an entry. One that is missing or unreadable counts as empty. */
function readEntry(key) {
	try {
		return JSON.parse(localStorage.getItem(key)) ?? {};
	}
	catch {
		return {};
	}
}

/** Read the page's settings, with the usual value for each that was never changed. */
export function readPage() {
	return {...DEFAULT_PAGE, ...readEntry(PAGE_KEY)};
}

/** Keep the page's settings. */
export function savePage(page) {
	localStorage.setItem(PAGE_KEY, JSON.stringify(page));
}

/** Read what is kept for a model, as an object without the choices that were never made. */
export function readModelChoices(modelId) {
	return readEntry(MODELS_KEY)[modelId] ?? {};
}

/** Keep some choices for a model. */
export function saveModelChoices(modelId, choices) {
	const all = readEntry(MODELS_KEY);
	all[modelId] = {...all[modelId], ...choices};
	localStorage.setItem(MODELS_KEY, JSON.stringify(all));
}
