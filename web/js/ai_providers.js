// The programs that can be the AI, as the server's settings describe them. Only this file knows how they are written there.

/** The setting that names the chosen program, or "" for none. */
export const PROVIDER = "ai_provider";

/** The setting of one program's `field`: "program", "model", "effort" or "command". */
export const settingOf = (id, field) => `ai.${id}.${field}`;

/** Whether a program is a command of the user's own, which is never there to be found. */
const isOwnCommand = ({rows}) => rows.command;

/** The programs to choose from: those on this PC, then the user's own command, then those not installed. */
export function listProviders(settings) {
	const rank = (provider) => (isOwnCommand(provider) ? 1 : Number(!provider.found) * 2);
	return [...settings.providers].sort((one, two) => rank(one) - rank(two));
}

/** The chosen program, or undefined. */
export function chosenProvider(settings) {
	return settings.providers.find(({id}) => id === settings[PROVIDER]);
}

/** The options of the dropdown that chooses one. */
export function providerOptions(settings) {
	const named = listProviders(settings).map((provider) => ({
		value: provider.id,
		label: provider.found || isOwnCommand(provider) ? provider.name : `${provider.name} (not installed)`,
	}));
	return [{value: "", label: "None"}, ...named];
}
