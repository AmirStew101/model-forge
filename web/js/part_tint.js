// Colors the selected parts on the model by their skin weights, or whole meshes, and dims everything else a little.
//
// Every vertex gets one number, how much the selected bones move it, and the model's own materials mix the color in by
// it. So a new selection only fills in numbers; nothing is loaded or built again.

import * as THREE from "three";

/** Color of the selected parts and how strongly it covers the model's own. */
const TINT = new THREE.Color(0x35e0c0);

/** Color of parts at fault. */
const FAULT_TINT = new THREE.Color(0xff3b30);
const TINT_STRENGTH = 0.55;

/** How bright the rest of the model stays while parts are selected. */
const REST_BRIGHTNESS = 0.6;

export class PartTint {
	/** `meshes` are the model's own. */
	constructor(meshes) {
		this.meshes = meshes;
		/** 1 while parts are selected, else 0; shared by all materials. */
		this.amount = {value: 0};
		this.color = {value: TINT};
		const materials = new Set(meshes.flatMap((mesh) => mesh.material));
		materials.forEach((material) => this.extend(material));
	}

	/** Teach a material to mix the color in. */
	extend(material) {
		material.onBeforeCompile = (shader) => {
			shader.uniforms.tintAmount = this.amount;
			shader.uniforms.tintColor = this.color;
			shader.vertexShader = shader.vertexShader
				.replace("#include <common>", "#include <common>\nattribute float partWeight;\nvarying float vPartWeight;")
				.replace("#include <begin_vertex>", "#include <begin_vertex>\nvPartWeight = partWeight;");
			shader.fragmentShader = shader.fragmentShader
				.replace(
					"#include <common>",
					"#include <common>\nuniform float tintAmount;\nuniform vec3 tintColor;\nvarying float vPartWeight;",
				)
				.replace("#include <color_fragment>", `#include <color_fragment>
					vec3 tinted = mix(
						diffuseColor.rgb * ${REST_BRIGHTNESS.toFixed(2)},
						mix(diffuseColor.rgb, tintColor, ${TINT_STRENGTH.toFixed(2)}),
						vPartWeight
					);
					diffuseColor.rgb = mix(diffuseColor.rgb, tinted, tintAmount);`);
		};
	}

	/** The numbers of a mesh's vertices, made when they are first needed. */
	weightsOf({geometry}) {
		if (!geometry.attributes.partWeight) {
			const {count} = geometry.attributes.position;
			geometry.setAttribute("partWeight", new THREE.BufferAttribute(new Float32Array(count), 1));
		}
		return geometry.attributes.partWeight;
	}

	/** Color these meshes all over. */
	showMeshes(chosen) {
		this.amount.value = 1;
		this.color.value = TINT;
		for (const mesh of this.meshes) {
			const partWeight = this.weightsOf(mesh);
			partWeight.array.fill(chosen.has(mesh) ? 1 : 0);
			partWeight.needsUpdate = true;
		}
	}

	/** Color what these bones move, with `isFault` in the color of a fault. An empty set shows the model as it is. */
	show(bones, isFault = false) {
		this.color.value = isFault ? FAULT_TINT : TINT;
		this.amount.value = bones.size > 0 ? 1 : 0;
		if (bones.size === 0) {
			return;
		}
		for (const mesh of this.meshes) {
			const partWeight = this.weightsOf(mesh);
			const {skinIndex, skinWeight} = mesh.geometry.attributes;
			partWeight.needsUpdate = true;
			if (!mesh.isSkinnedMesh) {
				partWeight.array.fill(0);
				continue;
			}
			const chosen = mesh.skeleton.bones.map((bone) => bones.has(bone));
			for (let vertex = 0; vertex < skinIndex.count; vertex += 1) {
				let weight = 0;
				for (let slot = 0; slot < 4; slot += 1) {
					if (chosen[skinIndex.getComponent(vertex, slot)]) {
						weight += skinWeight.getComponent(vertex, slot);
					}
				}
				partWeight.array[vertex] = weight;
			}
		}
	}
}
