// How a model's surface is drawn: with its textures, as plain clay, or as wires.

import * as THREE from "three";

/** What clay takes off a material, and what it puts on. */
const MAPS = ["map", "normalMap", "roughnessMap", "metalnessMap", "emissiveMap", "aoMap"];
const CLAY = {
	color: new THREE.Color(0xa7a29a),
	emissive: new THREE.Color(0x000000),
	metalness: 0,
	roughness: 0.85,
	vertexColors: false,
};

export class Surface {
	/** `materials` are the model's own. */
	constructor(materials) {
		this.materials = materials;
		/** What each material was like before it became clay, or null while the textures show. */
		this.kept = null;
	}

	/** Draw the surface with or without textures, and filled or as wires. */
	show({clay, wireframe}) {
		this.materials.forEach((material) => {
			material.wireframe = wireframe;
		});
		if (clay && !this.kept) {
			this.kept = new Map(this.materials.map((material) => [material, this.takeOff(material)]));
		}
		else if (!clay && this.kept) {
			this.kept.forEach((before, material) => {
				Object.assign(material, before);
				material.needsUpdate = true;
			});
			this.kept = null;
		}
	}

	/** Make a material plain clay. Returns what it had before. */
	takeOff(material) {
		const names = [...MAPS, ...Object.keys(CLAY)].filter((name) => name in material);
		const before = Object.fromEntries(names.map((name) => [name, material[name]]));
		names.forEach((name) => {
			material[name] = CLAY[name] ?? null;
		});
		material.needsUpdate = true;
		return before;
	}
}
