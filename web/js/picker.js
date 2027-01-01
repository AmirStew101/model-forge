// Finds the bone or the prop under the pointer by drawing one pixel in which the color stands for it.
//
// The models have hundreds of thousands of triangles that bend with the bones, which is far too much to search on the
// processor for every click, and is what the graphics card does anyway.

import * as THREE from "three";

/** Layer that only the model's own meshes are on, so the floor, props and lines are left out. */
export const MODEL_LAYER = 1;

/** Layer that one prop at a time is put on while it is looked for. */
const PROP_LAYER = 2;

/** The one pixel, and the camera and material it is drawn with. */
const target = new THREE.WebGLRenderTarget(1, 1);
const pixel = new Uint8Array(4);
const pickMaterial = new THREE.MeshBasicMaterial({side: THREE.DoubleSide});

/** What the props are drawn with. Half blue tells them from the model, and red gives the prop's number. */
const propMaterial = new THREE.MeshBasicMaterial({side: THREE.DoubleSide});
const PROP_BLUE = 0.5;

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
 * Find what is at a place in a picture: {bone}, the number of the bone that most moves the surface there, {prop}, the id of
 * a prop that is in front, or {} where neither is. `x` and `y` are in pixels from the picture's top left corner, `width`
 * and `height` its size. `props` holds the objects of the props to look at by id; without it the model alone counts.
 */
export function pickThing(renderer, scene, camera, {x, y, width, height}, props = new Map()) {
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

	// The props go over the same pixel, which keeps how far the model is, so one behind it does not show.
	const shown = [...props].filter(([, object]) => object.visible);
	scene.overrideMaterial = propMaterial;
	camera.layers.set(PROP_LAYER);
	shown.forEach(([, object], index) => {
		propMaterial.color.setRGB(index / 255, 0, PROP_BLUE, THREE.LinearSRGBColorSpace);
		object.traverse((part) => part.layers.enable(PROP_LAYER));
		renderer.render(scene, camera);
		object.traverse((part) => part.layers.disable(PROP_LAYER));
	});
	renderer.readRenderTargetPixels(target, 0, 0, 1, 1, pixel);

	renderer.setRenderTarget(null);
	renderer.setClearColor(clearColor, clearAlpha);
	camera.clearViewOffset();
	camera.layers.mask = layers;
	renderer.shadowMap.autoUpdate = shadows;
	scene.overrideMaterial = null;
	scene.background = background;
	if (pixel[2] === 0) {
		return {};
	}
	return pixel[2] < 255 ? {prop: shown[pixel[0]][0]} : {bone: pixel[0] + 256 * pixel[1]};
}
