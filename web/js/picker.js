// Finds the bone under the pointer by drawing one pixel of the model in which the color stands for a bone.
//
// The models have hundreds of thousands of triangles that bend with the bones, which is far too much to search on the
// processor for every click, and is what the graphics card does anyway.

import * as THREE from "three";

/** Layer that only the model's own meshes are on, so the floor, props and lines are left out. */
export const MODEL_LAYER = 1;

/** The one pixel, and the camera and material it is drawn with. */
const target = new THREE.WebGLRenderTarget(1, 1);
const pixel = new Uint8Array(4);
const pickMaterial = new THREE.MeshBasicMaterial({side: THREE.DoubleSide});

// A bone's number goes into red and green; blue says that there is a model at all.
pickMaterial.onBeforeCompile = (shader) => {
	shader.vertexShader = shader.vertexShader
		.replace("#include <common>", "#include <common>\nattribute float strongestBone;\nflat varying float vBone;")
		.replace("#include <begin_vertex>", "#include <begin_vertex>\nvBone = strongestBone;");
	shader.fragmentShader = shader.fragmentShader
		.replace("#include <common>", "#include <common>\nflat varying float vBone;")
		.replace(
			"#include <dithering_fragment>",
			"gl_FragColor = vec4(mod(vBone, 256.0) / 255.0, floor(vBone / 256.0) / 255.0, 1.0, 1.0);",
		);
};

/** Give every vertex of the model's meshes the number of the bone that moves it most. */
export function preparePicking(meshes) {
	for (const mesh of meshes) {
		mesh.layers.enable(MODEL_LAYER);
		const {skinIndex, skinWeight, position} = mesh.geometry.attributes;
		const strongest = new Float32Array(position.count);
		if (skinIndex) {
			for (let vertex = 0; vertex < position.count; vertex += 1) {
				let best = 0;
				for (let slot = 1; slot < 4; slot += 1) {
					if (skinWeight.getComponent(vertex, slot) > skinWeight.getComponent(vertex, best)) {
						best = slot;
					}
				}
				strongest[vertex] = skinIndex.getComponent(vertex, best);
			}
		}
		mesh.geometry.setAttribute("strongestBone", new THREE.BufferAttribute(strongest, 1));
	}
}

/**
 * Find the number of the bone that most moves the surface at a place in a picture, or null where the model is not.
 * `x` and `y` are in pixels from the picture's top left corner, `width` and `height` its size.
 */
export function pickBone(renderer, scene, camera, {x, y, width, height}) {
	const {background} = scene;
	const clearColor = renderer.getClearColor(new THREE.Color());
	const clearAlpha = renderer.getClearAlpha();
	const layers = camera.layers.mask;
	const shadows = renderer.shadowMap.autoUpdate;

	scene.background = null;
	scene.overrideMaterial = pickMaterial;
	renderer.shadowMap.autoUpdate = false;
	camera.layers.set(MODEL_LAYER);
	camera.setViewOffset(width, height, Math.floor(x), Math.floor(y), 1, 1);
	renderer.setRenderTarget(target);
	renderer.setClearColor(0x000000, 0);
	renderer.clear();
	renderer.render(scene, camera);
	renderer.readRenderTargetPixels(target, 0, 0, 1, 1, pixel);

	renderer.setRenderTarget(null);
	renderer.setClearColor(clearColor, clearAlpha);
	camera.clearViewOffset();
	camera.layers.mask = layers;
	renderer.shadowMap.autoUpdate = shadows;
	scene.overrideMaterial = null;
	scene.background = background;
	return pixel[2] > 0 ? pixel[0] + 256 * pixel[1] : null;
}
