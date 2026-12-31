// The server's settings that are a path: what each may be, for the rows in Settings and in the Setup panel.

/** By the server's name: whether it is a file or a folder, its endings, the title of Browse, and what an empty one means. */
const PATHS = {
	blender: {want: "file", ext: [".exe"], title: "Choose Blender’s program (blender.exe)"},
	checker_dir: {want: "folder", title: "Choose the checker’s folder"},
	modeling_scripts_dir: {want: "folder", title: "Choose the modeling scripts’ folder"},
	game_dir: {want: "folder", title: "Choose your game’s folder"},
	ai_workspace_root: {want: "folder", title: "Choose the AI’s work folder", missing: "path_first_use"},
};

/** What does not work while a setting is empty and nothing was found for it. */
export const UNSET = {
	blender: "Without Blender you can look, compare and take notes, but not edit, audit or bring in other kinds of file.",
	checker_dir: "Without it Run checks is off.",
	modeling_scripts_dir: "Without it the audit is off.",
	game_dir: "Without it Send to game is off.",
};

/** What a file row needs to choose this setting, or null for a setting that is no path. */
export function pathChoice(name) {
	return PATHS[name] ? {...PATHS[name], placeholder: "Not set"} : null;
}

/** Whether a setting is not the user's own choice, so there is nothing to put back. */
export function isUsual(settings, name) {
	return settings.own ? !settings.own.includes(name) : !settings[name];
}
