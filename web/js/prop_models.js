// Loads the props' GLBs when they are first needed, each file once however many hands hold it.

import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";
import {showError} from "./state.js";

/** The loaded files by name of their content: an object to make copies of, or null while a file is on its way. */
const files = new Map();

/**
 * Get a copy of a prop's model that shares its shapes and pictures with the others, or null while it is loading;
 * `onLoad` is then called once it is there.
 */
export function copyProp(prop, onLoad) {
	if (!files.has(prop.file)) {
		files.set(prop.file, null);
		new GLTFLoader().loadAsync(prop.glb).then((gltf) => {
			gltf.scene.traverse((object) => {
				object.castShadow = object.isMesh === true;
				object.receiveShadow = object.castShadow;
			});
			files.set(prop.file, gltf.scene);
			onLoad();
		}, (error) => {
			console.error(error);
			showError(new Error(`The prop ${prop.name} could not be loaded.`));
		});
	}
	return files.get(prop.file)?.clone() ?? null;
}
