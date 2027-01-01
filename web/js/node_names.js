// The names of a model's nodes. three.js takes the dots out of the names it uses itself, and keeps the file's own.

/** Name a node has in the GLB. */
export function nameInFile(node) {
	return node.userData.name ?? node.name;
}
