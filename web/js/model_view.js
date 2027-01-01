// One loaded version of a model in a scene of its own: its lights, floor, skeleton overlay and posed clip.

import * as THREE from "three";
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js";
import {BalanceOverlay} from "./balance_overlay.js";
import {FaultOverlay} from "./fault_overlay.js";
import {BACKGROUND_HUE, BACKGROUND_SATURATION} from "./look.js";
import {nameInFile} from "./node_names.js";
import {PartTint} from "./part_tint.js";
import {preparePicking} from "./picker.js";
import {readRows} from "./place.js";
import {changeBone} from "./pose_rule.js";
import {Surface} from "./surface.js";

/** Color of the selected bones' lines. */
const PART_COLOR = 0xffe08a;

/** Floor grid: its side in meters, which is also its number of squares. */
const GRID_SIZE = 20;

/** Points of the model that are looked at to fit it into a picture, at most this many for each mesh. */
const OUTLINE_POINTS = 3000;

/** Least way over the floor, in meters, that makes a bone the one that carries the model. */
const LEAST_TRAVEL = 0.05;

/** Half the side of the square around the origin that gets shadows, in meters. */
const SHADOW_REACH = 5;

/** Add the lights: sky and ground light, a key light in front for the form and the shadow, and a weak one behind. */
function addLights(scene) {
	const key = new THREE.DirectionalLight(0xfff4e6, 2.6);
	key.position.set(3, 6, 5);
	key.castShadow = true;
	key.shadow.mapSize.set(2048, 2048);
	key.shadow.bias = -0.0005;
	key.shadow.normalBias = 0.02;
	Object.assign(key.shadow.camera, {
		left: -SHADOW_REACH,
		right: SHADOW_REACH,
		top: SHADOW_REACH,
		bottom: -SHADOW_REACH,
		near: 0.5,
		far: 20,
	});
	// A weak light from behind, so the view from there shows form too.
	const back = new THREE.DirectionalLight(0xdce6ff, 1.1);
	back.position.set(-3, 4, -5);
	scene.add(new THREE.HemisphereLight(0xdfe8f5, 0x4d4840, 1.9), key, back);
}

/** Add the floor: a grid of one-meter squares and a plane that shows only the shadow. Returns the grid. */
function addFloor(scene) {
	const grid = new THREE.GridHelper(GRID_SIZE, GRID_SIZE, 0x8d939b, 0x656a72);
	const plane = new THREE.PlaneGeometry(GRID_SIZE, GRID_SIZE);
	const shadow = new THREE.Mesh(plane, new THREE.ShadowMaterial({opacity: 0.35}));
	shadow.rotation.x = -Math.PI / 2;
	// Just under the grid, so the lines stay clean.
	shadow.position.y = -0.002;
	shadow.receiveShadow = true;
	scene.add(grid, shadow);
	return grid;
}

/** Largest distance over the floor between a bone's first place and any other in a set of clips, in meters. */
function boneTravel(bone, clips) {
	// A mirrored parent has a negative size across, and a distance has none.
	const scale = Math.abs(bone.parent.getWorldScale(new THREE.Vector3()).x);
	const turn = bone.parent.getWorldQuaternion(new THREE.Quaternion());
	const point = new THREE.Vector3();
	let farthest = 0;
	for (const clip of clips) {
		const track = clip.tracks.find((entry) => entry.name === `${bone.name}.position`);
		const values = track?.values ?? [];
		for (let index = 3; index < values.length; index += 3) {
			point.set(values[index] - values[0], values[index + 1] - values[1], values[index + 2] - values[2]);
			point.applyQuaternion(turn);
			farthest = Math.max(farthest, Math.hypot(point.x, point.z) * scale);
		}
	}
	return farthest;
}

/**
 * Find the bone that carries the model over the floor: the first from the root down that travels in any clip. Many
 * rigs keep the root bone still and move the pelvis. When none travels it is the root bone, or null without bones.
 */
function findCarrier(root, clips) {
	const bones = [];
	root.traverse((object) => {
		if (object.isBone) {
			bones.push(object);
		}
	});
	return bones.find((bone) => boneTravel(bone, clips) > LEAST_TRAVEL) ?? bones[0] ?? null;
}

/** A version's model, ready to be posed and drawn. */
export class ModelView {
	/** `gltf` is the loader's result. */
	constructor(gltf) {
		this.scene = new THREE.Scene();
		this.scene.background = new THREE.Color();
		addLights(this.scene);
		this.grid = addFloor(this.scene);

		this.root = gltf.scene;
		/** The model's own meshes; props hang on its bones as well but are not among them. */
		this.meshes = [];
		this.root.traverse((object) => {
			if (object.isMesh) {
				this.meshes.push(object);
				object.castShadow = true;
				object.receiveShadow = true;
				// The bounds are those of the rest pose, so a moved limb could be cut from the picture.
				object.frustumCulled = false;
			}
		});
		this.scene.add(this.root);

		this.skeleton = new THREE.SkeletonHelper(this.root);
		this.skeleton.visible = false;
		this.scene.add(this.skeleton);

		/** Box around the model in its rest pose, for the cameras. */
		this.bounds = new THREE.Box3().setFromObject(this.root);

		/** Points of the model in its rest pose, for framing it. */
		this.restOutline = this.getOutline(new THREE.Vector3());

		/** The bones by their names in the GLB, from the root down. three.js takes the dots out of the names it uses. */
		this.bones = new Map();
		this.root.traverse((object) => {
			if (object.isBone) {
				this.bones.set(nameInFile(object), object);
			}
		});
		/** How each bone stands at rest, by name: {quaternion} in its parent, and {turned, at} in the scene. */
		this.rest = new Map([...this.bones].map(([name, bone]) => [name, {
			quaternion: bone.quaternion.clone(),
			turned: bone.getWorldQuaternion(new THREE.Quaternion()),
			at: bone.getWorldPosition(new THREE.Vector3()),
		}]));
		this.tint = new PartTint(this.meshes);
		this.surface = new Surface([...new Set(this.meshes.flatMap((mesh) => mesh.material))]);
		this.balance = new BalanceOverlay(this.scene);
		this.faultMarks = new FaultOverlay(this);
		preparePicking(this.meshes);

		/** The selected bones, and lines along them. */
		this.selected = [];
		this.partLines = new THREE.LineSegments(
			new THREE.BufferGeometry(),
			new THREE.LineBasicMaterial({color: PART_COLOR, depthTest: false, transparent: true}),
		);
		this.partLines.frustumCulled = false;
		this.partLines.renderOrder = 1;
		this.scene.add(this.partLines);

		/** Bones a pose by hand has moved off the clip's own pose, as {bone, quaternion, position} to go back to. */
		this.posed = [];

		/** The props hung on the bones, by id. */
		this.props = new Map();

		/** The bone the following cameras go with, and its place in the rest pose. */
		this.carrier = findCarrier(this.root, gltf.animations);
		this.carrierRest = this.carrier?.getWorldPosition(new THREE.Vector3());

		this.mixer = new THREE.AnimationMixer(this.root);
		this.clips = new Map(gltf.animations.map((clip) => [clip.name, clip]));
		/** The clip being posed, or null while this version does not have the selected one. */
		this.action = null;
	}

	/** Take on how the surroundings look: the grid on or off, and how light the background is, from 0 to 100. */
	setLook({grid, shade}) {
		this.grid.visible = grid;
		this.scene.background.setHSL(BACKGROUND_HUE, BACKGROUND_SATURATION, shade / 100, THREE.SRGBColorSpace);
	}

	/** Switch to a clip by name. Without that clip the model is hidden; null stands for no clip at all, the rest pose. */
	setClip(name) {
		const clip = this.clips.get(name);
		// Stopping puts bones and shapes the next clip does not key back to rest.
		this.mixer.stopAllAction();
		this.action = clip ? this.mixer.clipAction(clip).play() : null;
		this.root.visible = clip !== undefined || name === null;
	}

	/**
	 * Pose the clip at a time in seconds. Past its end it holds the last pose. `changes` are those of a pose by hand, by
	 * bone, and `weight` says how much of them there is at this time.
	 */
	setTime(seconds, changes = {}, weight = 0) {
		// The mixer writes only what has changed since its last time, so the bones go back to what it wrote first.
		for (const {bone, quaternion, position} of this.posed) {
			bone.quaternion.copy(quaternion);
			bone.position.copy(position);
		}
		this.posed = [];
		if (this.action) {
			this.action.time = Math.min(seconds, this.action.getClip().duration);
			this.mixer.update(0);
		}
		for (const [name, change] of Object.entries(changes)) {
			const bone = this.bones.get(name);
			if (bone && weight > 0) {
				this.posed.push({bone, quaternion: bone.quaternion.clone(), position: bone.position.clone()});
				changeBone(bone, change, weight);
			}
		}
		this.drawParts();
	}

	/**
	 * Show these parts as selected: skin in color, bones as lines. A `meshName` colors that whole mesh instead, and
	 * `atFault` are parts whose skin takes the color of a fault in place of the selected ones, or null.
	 */
	setParts(names, meshName, atFault = null) {
		const bonesOf = (parts) => parts.map((name) => this.bones.get(name)).filter(Boolean);
		this.selected = bonesOf(names);
		if (atFault) {
			this.tint.show(new Set(bonesOf(atFault)), true);
		}
		else if (meshName === null) {
			this.tint.show(new Set(this.selected));
		}
		else {
			this.tint.showMeshes(new Set(this.meshes.filter((mesh) => this.belongsTo(mesh, meshName))));
		}
		this.drawParts();
	}

	/** Whether a mesh is the one with this name in the GLB. A mesh of several materials is split below its node. */
	belongsTo(mesh, name) {
		for (let node = mesh; node && node !== this.root; node = node.parent) {
			if (nameInFile(node) === name) {
				return true;
			}
		}
		return false;
	}

	/** Draw the lines of the selected bones where they are now, each from its joint to the joints below it. */
	drawParts() {
		this.partLines.visible = this.selected.length > 0 && this.root.visible;
		if (!this.partLines.visible) {
			return;
		}
		this.root.updateWorldMatrix(true, true);
		const points = [];
		for (const bone of this.selected) {
			const joint = new THREE.Vector3().setFromMatrixPosition(bone.matrixWorld);
			for (const child of bone.children.filter((entry) => entry.isBone)) {
				points.push(joint, new THREE.Vector3().setFromMatrixPosition(child.matrixWorld));
			}
		}
		this.partLines.geometry.dispose();
		this.partLines.geometry = new THREE.BufferGeometry().setFromPoints(points);
	}

	/**
	 * What the model is made of, for the rest of the page: {bones: [{name, parent}], keyed: {<clip>: [names]}, scale,
	 * mirrored}. `scale` is the meters in one unit, and `mirrored` whether the bones are turned inside out.
	 */
	describeRig() {
		const names = new Map([...this.bones].map(([name, bone]) => [bone.name, name]));
		/** The nearest bone above one, past nodes between them that are no bones, or null at the top. */
		const parentOf = (bone) => {
			let above = bone.parent;
			while (above && !above.isBone) {
				above = above.parent;
			}
			return above ? names.get(above.name) ?? null : null;
		};
		const bones = [...this.bones].map(([name, bone]) => ({name, parent: parentOf(bone)}));
		const keyed = {};
		for (const [clipName, clip] of this.clips) {
			const nodes = clip.tracks.map((track) => names.get(track.name.slice(0, track.name.lastIndexOf("."))));
			keyed[clipName] = [...new Set(nodes)].filter(Boolean);
		}
		const [first] = this.bones.values();
		// Of a space that is turned inside out, three.js gives the size across as less than nothing.
		const across = first ? first.parent.getWorldScale(new THREE.Vector3()).x : 1;
		return {bones, keyed, scale: Math.abs(across), mirrored: across < 0};
	}

	/** Name of a bone of the model's skins by its number, as pickThing gives it, or null for a model without a skin. */
	boneByNumber(number) {
		const skinned = this.meshes.find((mesh) => mesh.isSkinnedMesh);
		return skinned ? nameInFile(skinned.skeleton.bones[number]) : null;
	}

	/**
	 * Find the bone whose line passes closest to a place in the picture, within `reach`, or null. `toPicture` turns a
	 * point of the scene into a place in the picture, in pixels.
	 */
	boneNear(place, reach, toPicture) {
		let nearest = null;
		let least = reach;
		const line = new THREE.Line3();
		const closest = new THREE.Vector3();
		for (const [name, bone] of this.bones) {
			for (const child of bone.children.filter((entry) => entry.isBone)) {
				toPicture(line.start.setFromMatrixPosition(bone.matrixWorld));
				toPicture(line.end.setFromMatrixPosition(child.matrixWorld));
				const distance = line.closestPointToPoint(place, true, closest).distanceTo(place);
				if (distance < least) {
					least = distance;
					nearest = name;
				}
			}
		}
		return nearest;
	}

	/** Hang exactly these props on their bones. `getCopy` gives a prop's model, or null while it is loading. */
	showProps(props, getCopy) {
		const wanted = new Set(props.map((prop) => prop.id));
		for (const [id, copy] of this.props) {
			copy.visible = wanted.has(id);
		}
		for (const prop of props) {
			const bone = this.bones.get(prop.bone);
			const copy = bone && !this.props.has(prop.id) ? getCopy(prop) : null;
			if (copy) {
				const holder = new THREE.Group();
				holder.matrixAutoUpdate = false;
				holder.matrix.copy(readRows(prop.matrix));
				holder.userData = {file: prop.file, bone: prop.bone};
				holder.add(copy);
				bone.add(holder);
				this.props.set(prop.id, holder);
			}
		}
	}

	/** Bring the props that hang here in step with what they are now. One with another file or bone is taken off. */
	followProps(props) {
		const now = new Map(props.map((prop) => [prop.id, prop]));
		for (const [id, holder] of this.props) {
			const prop = now.get(id);
			if (prop?.file === holder.userData.file && prop.bone === holder.userData.bone) {
				holder.matrix.copy(readRows(prop.matrix));
				holder.matrixWorldNeedsUpdate = true;
			}
			else {
				holder.removeFromParent();
				this.props.delete(id);
			}
		}
	}

	/** Take all props off again before the model goes. Their shapes are shared and stay. */
	dropProps() {
		this.props.forEach((holder) => holder.removeFromParent());
		this.props.clear();
	}

	/** How far the pose has carried the model over the floor from its rest place. The height is always 0. */
	getTravel() {
		if (this.carrier === null) {
			return new THREE.Vector3();
		}
		return this.carrier.getWorldPosition(new THREE.Vector3()).sub(this.carrierRest).setY(0);
	}

	/** Points spread over the whole model in its present pose, moved back by `travel`. */
	getOutline(travel) {
		const points = [];
		this.root.updateWorldMatrix(true, true);
		this.meshes.forEach((object) => {
			const count = object.geometry.attributes.position.count;
			const stride = Math.ceil(count / OUTLINE_POINTS);
			for (let index = 0; index < count; index += stride) {
				const point = object.getVertexPosition(index, new THREE.Vector3());
				points.push(point.applyMatrix4(object.matrixWorld).sub(travel));
			}
		});
		return points;
	}

	/** Free everything the model holds on the graphics card. */
	dispose() {
		this.dropProps();
		this.faultMarks.dispose();
		// Clay has taken the textures off the materials, and they have to be there to be freed.
		this.surface.show({clay: false, wireframe: false});
		this.mixer.stopAllAction();
		this.scene.traverse((object) => {
			object.geometry?.dispose();
			object.skeleton?.dispose();
			object.shadow?.dispose();
			for (const material of [object.material ?? []].flat()) {
				for (const value of Object.values(material)) {
					if (value?.isTexture) {
						value.source.data?.close?.();
						value.dispose();
					}
				}
				material.dispose();
			}
		});
	}
}

/** Load a GLB. `onProgress` is called with the loaded part from 0 to 1, or null when the size is not known. */
export async function loadModelView(url, onProgress) {
	const gltf = await new GLTFLoader().loadAsync(url, (event) => {
		onProgress(event.total > 0 ? event.loaded / event.total : null);
	});
	return new ModelView(gltf);
}
