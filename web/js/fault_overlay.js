// Draws a picked fault into a model's scene, where it happens: a joint's allowed range and its turn now, the part before and
// after a jump, the floor under a point that is too low or too high, or the way of a foot that slides.
//
// The checker gives numbers and names, and the model gives the places. A mark moves with the clip when the checker gave its
// value for every frame; otherwise it stays as it is on the worst one.

import * as THREE from "three";
import {limitText, pastLimit, valueAt, valueText} from "./fault_words.js";
import {nameInFile} from "./node_names.js";

const ALLOWED = 0x5fd07a;
const FAULT = 0xff5a4f;
const BEFORE = 0x6ea8ff;
const PLAIN = 0xe4e7eb;

/** Measures of a joint by what turns in them: away from rest, about its own length, to the side, or as a hinge. */
const TURNS = ["turn", "opening", "not shut"];
const TWISTS = ["twist", "thumb_twist", "forearm_roll", "wrist_twist"];
const SIDES = ["spread", "thumb_spread", "wrist_tilt", "elbow_sideways"];
const BENDS = ["elbow_bend", "bend", "wrist_nod", "curl", "thumb_curl"];

/** Those of them that are about the length of the part above, not of the part itself. */
const ABOUT_PARENT = ["forearm_roll", "wrist_twist"];

/** Length of a gauge's hand as a part of the bone's, and the shortest and longest it is, in meters. */
const HAND_SHARE = 0.9;
const SHORTEST = 0.05;
const LONGEST = 0.3;

/** Least length of a gauge in the picture, and the height of a line of a label, in pixels. */
const LEAST_PIXELS = 70;
const LABEL_PIXELS = 16;

/** Room between a label and its place, as a part of the label's width. */
const LABEL_GAP = 0.08;

/**
 * How far past its limit a joint is drawn at least, in degrees, so that a small fault can be seen. The label is exact. A
 * twist is drawn on no edge of the part, so its hand may be farther off than one that lies along the bone.
 */
const LEAST_SEEN = 8;
const LEAST_TWIST_SEEN = 20;

/** How far over the floor flat things are drawn, and half the side of the piece of floor, in meters. */
const LIFT = 0.008;
const FLOOR_HALF = 0.35;

/** Points of the skin that are looked at for the lowest one, at most. */
const LOWEST_POINTS = 2000;

/** Make a material that shows through the model. */
function seeThrough(color, opacity = 1) {
	return new THREE.MeshBasicMaterial({
		color, opacity, transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide,
	});
}

/** A turn about an axis by degrees. */
const turnBy = (axis, degrees) => new THREE.Quaternion().setFromAxisAngle(axis, THREE.MathUtils.degToRad(degrees));

/** Where an object is and how it is turned in the scene. */
const placeOf = (object) => object.getWorldPosition(new THREE.Vector3());
const turnOf = (object) => object.getWorldQuaternion(new THREE.Quaternion());

/** The part of a direction at right angles to an axis, of length 1, or null when there is next to none. */
function across(direction, axis) {
	const flat = direction.clone().addScaledVector(axis, -direction.dot(axis));
	return flat.length() > 0.2 ? flat.normalize() : null;
}

/** A direction at right angles to an axis: to the front when that is one, where a turn about a limb shows best. */
const anyAcross = (axis) => across(new THREE.Vector3(0, 0, 1), axis) ?? across(new THREE.Vector3(1, 0, 0), axis);

/** Degrees from one direction to another about an axis, from -180 to 180. */
function degreesBetween(from, to, axis) {
	return THREE.MathUtils.radToDeg(Math.atan2(from.clone().cross(to).dot(axis), from.dot(to)));
}

/** The direction of a bone's length: to the one bone that goes on from it, or else its own Y axis. */
function lengthOf(bone) {
	const children = bone.children.filter((child) => child.isBone);
	const way = children.length === 1 ? placeOf(children[0]).sub(placeOf(bone)) : new THREE.Vector3();
	return way.length() > 1e-5 ? way.normalize() : new THREE.Vector3(0, 1, 0).applyQuaternion(turnOf(bone));
}

/** The nearest bone above one, past nodes between them that are no bones, or null at the top. */
function boneAbove(bone) {
	let above = bone.parent;
	while (above && !above.isBone) {
		above = above.parent;
	}
	return above;
}

/** A rod between two points of its group. */
function makeRod(from, to, radius, material) {
	const way = to.clone().sub(from);
	const rod = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, way.length(), 10), material);
	rod.position.copy(from).addScaledVector(way, 0.5);
	rod.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), way.normalize());
	return rod;
}

/** A label that always faces the camera and keeps its size in the picture. */
class Label {
	constructor() {
		this.canvas = document.createElement("canvas");
		this.texture = new THREE.CanvasTexture(this.canvas);
		this.texture.colorSpace = THREE.SRGBColorSpace;
		const material = new THREE.SpriteMaterial({map: this.texture, depthTest: false, depthWrite: false, sizeAttenuation: false});
		this.sprite = new THREE.Sprite(material);
		this.sprite.center.set(-LABEL_GAP, 0.5);
		this.sprite.renderOrder = 20;
		this.text = null;
	}

	/** Write lines as [text, color]. The first one is bold. */
	write(lines) {
		const text = JSON.stringify(lines);
		if (text === this.text) {
			return;
		}
		this.text = text;
		// Drawn at twice its size, so that it stays sharp on a screen with small pixels.
		const size = LABEL_PIXELS * 2;
		const pen = this.canvas.getContext("2d");
		const font = (index) => `${index === 0 ? "bold " : ""}${size * 0.78}px system-ui, sans-serif`;
		const widths = lines.map(([words], index) => {
			pen.font = font(index);
			return pen.measureText(words).width;
		});
		this.canvas.width = Math.ceil(Math.max(...widths) + size);
		this.canvas.height = Math.ceil(size * (lines.length * 1.15 + 0.4));
		pen.fillStyle = "#17191ce0";
		pen.roundRect(0, 0, this.canvas.width, this.canvas.height, size * 0.25);
		pen.fill();
		pen.textBaseline = "middle";
		lines.forEach(([words, color], index) => {
			pen.font = font(index);
			pen.fillStyle = `#${color.toString(16).padStart(6, "0")}`;
			pen.fillText(words, size * 0.5, size * (0.78 + index * 1.15));
		});
		// The picture has another size now, which a texture that is on the graphics card cannot take on.
		this.texture.dispose();
		this.texture.needsUpdate = true;
	}

	/** Keep the label's size in the picture. `perPixel` is the width of a pixel one meter away. */
	fit(perPixel) {
		const height = (this.canvas.height / 2) * perPixel;
		this.sprite.scale.set((height * this.canvas.width) / this.canvas.height, height, 1);
	}
}

/** What a label says of a fault at a frame: the value, in fault color while it is past the limit, and what is allowed. */
function valueLines(fault, value) {
	const isPast = pastLimit(fault, value) !== 0;
	const still = fault.series || fault.frame === null ? "" : ` on frame ${Number(fault.frame.toFixed(1))}`;
	const allowed = limitText(fault);
	return [[valueText(fault, value) + still, isPast ? FAULT : ALLOWED], ...(allowed ? [[`allowed: ${allowed}`, PLAIN]] : [])];
}

export class FaultOverlay {
	/** `view` is the ModelView the marks are drawn on. */
	constructor(view) {
		this.view = view;
		this.root = new THREE.Group();
		this.root.visible = false;
		view.scene.add(this.root);
		/** The fault the marks were made for, or null, and what draws them at a frame. */
		this.fault = null;
		this.draw = null;
		this.labels = [];
		/** The gauge, which is never drawn too small to see, and the length of its hand in meters. */
		this.gauge = null;
		this.gaugeSize = 1;
		/** The label of the gauge, and the way to it from the joint, for a hand that is 1 long. */
		this.gaugeLabel = null;
		this.gaugeTip = new THREE.Vector3();
	}

	/**
	 * Make the marks of a fault, or take them away with null. `poseAt` poses the model at a frame; the model is left at
	 * whatever frame was looked at last. Nothing happens for the fault that is drawn already.
	 */
	prepare(fault, poseAt) {
		if (fault === this.fault) {
			return;
		}
		this.clear();
		this.fault = fault;
		if (fault) {
			poseAt(fault.frame ?? 0);
			this.view.root.updateWorldMatrix(true, true);
			this.draw = this.makeMarks(fault, poseAt);
		}
		this.root.visible = this.draw !== null;
	}

	/** Draw the marks at a frame, with the model posed there. */
	show(frame) {
		if (this.draw) {
			this.root.visible = this.view.root.visible;
			this.view.root.updateWorldMatrix(true, true);
			this.draw(frame);
			this.root.traverse((object) => {
				object.frustumCulled = false;
			});
		}
	}

	/** Keep the labels, and a gauge on a small part, large enough in a picture of this height. */
	fit(camera, height) {
		if (!this.root.visible) {
			return;
		}
		const perPixel = (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))) / (camera.zoom * height);
		this.labels.forEach((label) => label.fit(perPixel));
		if (this.gauge) {
			const distance = camera.position.distanceTo(this.gauge.position);
			this.gauge.scale.setScalar(Math.max(this.gaugeSize, LEAST_PIXELS * perPixel * distance));
			this.gaugeLabel.sprite.position.copy(this.gauge.position).addScaledVector(this.gaugeTip, this.gauge.scale.x);
			// The label goes on from where the hand points, so that it does not lie over the gauge.
			const [joint, tip] = [this.gauge, this.gaugeLabel.sprite].map((mark) => mark.position.clone().project(camera).x);
			this.gaugeLabel.sprite.center.x = tip < joint ? 1 + LABEL_GAP : -LABEL_GAP;
			this.root.updateMatrixWorld(true);
		}
	}

	/** Places that have to be in the picture for the marks to be seen: their labels, and the joint of a gauge. */
	places() {
		const marks = [...this.labels.map((label) => label.sprite), ...(this.gauge ? [this.gauge] : [])];
		return this.root.visible ? marks.map((mark) => placeOf(mark)) : [];
	}

	/** Take every mark away and free it. */
	clear() {
		this.root.traverse((object) => {
			object.geometry?.dispose();
			object.material?.map?.dispose();
			object.material?.dispose();
		});
		this.root.clear();
		this.root.visible = false;
		this.draw = null;
		this.labels = [];
		this.gauge = null;
	}

	/** Free the marks when the model goes. */
	dispose() {
		this.clear();
		this.fault = null;
	}

	/** Add a label to a group. */
	addLabel(group = this.root) {
		const label = new Label();
		this.labels.push(label);
		group.add(label.sprite);
		return label;
	}

	/** Make what there is to draw of a fault. Returns the function that draws it at a frame, or null for nothing. */
	makeMarks(fault, poseAt) {
		const {check, what} = fault;
		const bone = this.view.bones.get(fault.parts?.[0]);
		if (check === "pop" && bone) {
			return this.makeGhosts([[fault.frame, BEFORE, "before"], [fault.frame + 1, FAULT, "after"]], bone, poseAt);
		}
		if (check === "loop" && bone) {
			// Past its end a clip holds its last pose.
			return this.makeGhosts([[Infinity, BEFORE, "last pose"], [0, FAULT, "first pose"]], bone, poseAt, false);
		}
		if (check === "floor" && typeof fault.value === "number") {
			return this.makeFloor(fault, bone);
		}
		if (check === "slide" && bone && fault.frames) {
			return this.makeWay(fault, bone, poseAt);
		}
		if (["join", "tell", "events", "kind", "aim", "roll"].includes(check) || !bone || typeof fault.value !== "number") {
			return null;
		}
		if (fault.unit === "°" && fault.range && what === "off its foot") {
			const axes = this.kneeAxes(bone);
			return axes && this.makeGauge(fault, axes);
		}
		const isJoint = [TURNS, TWISTS, SIDES, BENDS].some((list) => list.includes(what));
		if (fault.unit === "°" && fault.range && isJoint) {
			const axes = this.jointAxes(bone, what, fault.value);
			return axes && this.makeGauge(fault, axes);
		}
		// What ties several joints together, or is no angle, has its number where it is and nothing to draw it along.
		const label = this.addLabel();
		return (frame) => {
			label.sprite.position.copy(placeOf(bone));
			label.write(valueLines(fault, valueAt(fault, frame)));
		};
	}

	// A joint -----------------------------------------------------------------------------------

	/**
	 * Find about what a joint turns in a measure and where the measure is 0, from how it stands on the worst frame, where the
	 * turn is large enough to read. Returns a function giving {origin, axis, zero} of the joint as it stands now, or null
	 * for a measure that needs a bone above the joint where there is none.
	 */
	jointAxes(bone, what, value) {
		const carried = turnOf(bone.parent);
		const along = lengthOf(bone);
		const {quaternion: rest} = this.view.rest.get(nameInFile(bone));
		let axis;
		let hand = null;
		let measured = value;
		if (TURNS.includes(what)) {
			const turned = rest.clone().invert().multiply(bone.quaternion);
			const way = new THREE.Vector3(turned.x, turned.y, turned.z).multiplyScalar(turned.w < 0 ? -1 : 1);
			axis = (way.length() > 1e-5 ? way.normalize() : new THREE.Vector3(1, 0, 0)).applyQuaternion(rest).applyQuaternion(carried);
			measured = Math.abs(value);
		}
		else if (TWISTS.includes(what)) {
			axis = ABOUT_PARENT.includes(what) ? lengthOf(bone.parent) : along;
			const turned = rest.clone().invert().multiply(bone.quaternion);
			const own = axis.clone().applyQuaternion(turnOf(bone).invert());
			measured = THREE.MathUtils.radToDeg(2 * Math.atan2(new THREE.Vector3(turned.x, turned.y, turned.z).dot(own), turned.w));
			measured = THREE.MathUtils.euclideanModulo(measured + 180, 360) - 180;
			hand = anyAcross(axis);
		}
		else if (SIDES.includes(what)) {
			axis = this.palmAxis(bone, what);
			if (!axis) {
				return null;
			}
			const before = across(lengthOf(boneAbove(bone) ?? bone.parent), axis) ?? anyAcross(axis);
			measured = degreesBetween(before, across(along, axis) ?? before, axis);
			hand = before.applyQuaternion(turnBy(axis, measured * value < 0 ? -value : value));
		}
		else {
			const before = what.startsWith("thumb") ? this.restLength(bone) : lengthOf(bone.parent);
			axis = before.clone().cross(along);
			axis = axis.length() > 0.03 ? axis.normalize() : new THREE.Vector3(1, 0, 0).applyQuaternion(carried);
			measured = degreesBetween(across(before, axis) ?? along, across(along, axis) ?? along, axis);
		}
		// The checker counts one way as more and the other as less; here that is the way the part has really gone.
		if (measured * value < 0 || (TURNS.includes(what) && value < 0)) {
			axis.negate();
		}
		hand ??= across(along, axis) ?? anyAcross(axis);
		const zero = hand.applyQuaternion(turnBy(axis, -value));
		const carrier = TWISTS.includes(what) ? bone : bone.parent;
		const back = turnOf(carrier).invert();
		axis.applyQuaternion(back);
		zero.applyQuaternion(back);
		return () => {
			const turn = turnOf(carrier);
			return {origin: placeOf(bone), axis: axis.clone().applyQuaternion(turn), zero: zero.clone().applyQuaternion(turn)};
		};
	}

	/** The direction a bone's length has when only the part above it has moved. */
	restLength(bone) {
		const {quaternion: rest} = this.view.rest.get(nameInFile(bone));
		const own = lengthOf(bone).applyQuaternion(turnOf(bone).invert());
		return own.applyQuaternion(rest).applyQuaternion(turnOf(bone.parent));
	}

	/**
	 * The axis a part turns about to the side: for an elbow square to its hinge, for a hand or a finger out of the palm. Null
	 * for an elbow without a bone above it.
	 */
	palmAxis(bone, what) {
		if (what === "elbow_sideways") {
			const above = boneAbove(bone);
			if (!above) {
				return null;
			}
			const upper = this.view.rest.get(nameInFile(above));
			const fore = this.view.rest.get(nameInFile(bone));
			const wrist = this.view.rest.get(nameInFile(bone.children.find((child) => child.isBone) ?? bone));
			const hinge = fore.at.clone().sub(upper.at).normalize().cross(wrist.at.clone().sub(fore.at).normalize());
			if (hinge.length() > 1e-3) {
				hinge.applyQuaternion(upper.turned.clone().invert()).applyQuaternion(turnOf(above));
				return hinge.cross(lengthOf(bone)).normalize();
			}
		}
		// The hand is the nearest part, from this one up, that several others start from.
		let hand = bone;
		while (hand && hand.children.filter((child) => child.isBone).length < 2) {
			hand = boneAbove(hand);
		}
		if (hand) {
			const starts = hand.children.filter((child) => child.isBone).map(placeOf);
			const sideways = starts.at(-1).clone().sub(starts[0]);
			const axis = sideways.cross(lengthOf(hand));
			if (axis.length() > 1e-5) {
				return axis.normalize();
			}
		}
		return new THREE.Vector3(0, 0, 1).applyQuaternion(turnOf(bone.parent));
	}

	/** Where a knee points about its shin, counted from where its foot does. Null for a knee without a bone above it. */
	kneeAxes(knee) {
		const hip = boneAbove(knee);
		if (!hip) {
			return null;
		}
		const ankle = knee.children.find((child) => child.isBone && child.children.some((entry) => entry.isBone)) ?? knee;
		const rest = (bone) => this.view.rest.get(nameInFile(bone));
		const ways = [rest(knee).at.clone().sub(rest(hip).at), rest(ankle).at.clone().sub(rest(knee).at)].map((way) => way.normalize());
		const hinge = ways[0].cross(ways[1]).normalize().applyQuaternion(rest(ankle).turned.clone().invert());
		return () => {
			const origin = placeOf(knee);
			const shin = placeOf(ankle).sub(origin).normalize();
			const thigh = origin.clone().sub(placeOf(hip)).normalize();
			const foot = across(shin.clone().cross(hinge.clone().applyQuaternion(turnOf(ankle))), shin) ?? anyAcross(shin);
			const bent = across(shin.clone().cross(thigh.cross(shin)).normalize(), shin) ?? foot;
			return {origin, axis: degreesBetween(foot, bent, shin) < 0 ? shin.negate() : shin, zero: foot};
		};
	}

	/** Make a gauge: the allowed range as a green fan, what is past it in fault color, and a hand at the value. */
	makeGauge(fault, axesNow) {
		const group = new THREE.Group();
		this.root.add(group);
		this.gauge = group;
		const bone = this.view.bones.get(fault.parts[0]);
		const reach = bone.children.filter((child) => child.isBone).map((child) => placeOf(child).distanceTo(placeOf(bone)));
		this.gaugeSize = THREE.MathUtils.clamp(Math.max(0, ...reach) * HAND_SHARE, SHORTEST, LONGEST);
		const label = this.addLabel();
		this.gaugeLabel = label;
		// A turn away from rest or from the foot is allowed either way, and its value only says how far.
		const isEitherWay = fault.range[0] === null;
		const high = fault.range[1] ?? 180;
		const low = isEitherWay ? -high : fault.range[0];
		const green = seeThrough(ALLOWED);
		this.addFan(group, low, high, ALLOWED, 0.28);
		[low, high].forEach((limit) => group.add(makeRod(new THREE.Vector3(), this.onFan(limit), 0.014, green)));
		const past = new THREE.Group();
		group.add(past);
		const leastSeen = TWISTS.includes(fault.what) ? LEAST_TWIST_SEEN : LEAST_SEEN;
		let drawn = null;

		return (frame) => {
			const {origin, axis, zero} = axesNow();
			const sideways = axis.clone().cross(zero);
			group.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(zero, sideways, axis));
			group.position.copy(origin);
			const value = valueAt(fault, frame);
			const over = pastLimit(fault, value);
			const shown = over === 0 ? value : value - over + Math.sign(over) * Math.max(Math.abs(over), leastSeen);
			if (drawn !== shown) {
				drawn = shown;
				past.traverse((object) => {
					object.geometry?.dispose();
					object.material?.dispose();
				});
				past.clear();
				if (over !== 0) {
					this.addFan(past, value - over, shown, FAULT, 0.6);
				}
				past.add(makeRod(new THREE.Vector3(), this.onFan(shown, 1.15), 0.032, seeThrough(over === 0 ? PLAIN : FAULT)));
			}
			this.gaugeTip.copy(this.onFan(shown, 1.2)).applyQuaternion(group.quaternion);
			label.sprite.position.copy(origin).addScaledVector(this.gaugeTip, this.gaugeSize);
			label.write(valueLines(fault, value));
		};
	}

	/** A point of a gauge at some degrees, in the gauge's own space, where its hand is 1 long. */
	onFan(degrees, length = 1) {
		const angle = THREE.MathUtils.degToRad(degrees);
		return new THREE.Vector3(Math.cos(angle) * length, Math.sin(angle) * length, 0);
	}

	/** Add a fan from one degree to another with a round edge that also shows from the side. */
	addFan(group, from, to, color, opacity) {
		const [start, end] = [Math.min(from, to), Math.max(from, to)].map((degrees) => THREE.MathUtils.degToRad(degrees));
		const width = Math.min(end - start, Math.PI * 2);
		if (width < 0.002) {
			return;
		}
		const fan = new THREE.Mesh(new THREE.CircleGeometry(1, 48, start, width), seeThrough(color, opacity));
		const edge = new THREE.Mesh(new THREE.TorusGeometry(1, 0.016, 8, 48, width), seeThrough(color));
		edge.rotation.z = start;
		group.add(fan, edge);
	}

	// A jump ------------------------------------------------------------------------------------

	/**
	 * Make the part, with all that hangs on it, as it stands at two frames. `poses` are [frame, color, name]. With `hasValue`
	 * the second one's label also says how far apart they are.
	 */
	makeGhosts(poses, bone, poseAt, hasValue = true) {
		const moved = new Set();
		bone.traverse((object) => moved.add(object));
		for (const [frame, color, name] of poses) {
			poseAt(frame);
			this.view.root.updateWorldMatrix(true, true);
			const ghost = this.bakeSkin(moved, color);
			const origin = placeOf(bone);
			let tip = origin.clone().addScaledVector(lengthOf(bone), 0.05);
			if (ghost) {
				this.root.add(ghost);
				const points = ghost.geometry.attributes.position;
				const point = new THREE.Vector3();
				for (let index = 0; index < points.count; index += 1) {
					point.fromBufferAttribute(points, index);
					if (point.distanceToSquared(origin) > tip.distanceToSquared(origin)) {
						tip = point.clone();
					}
				}
			}
			this.root.add(makeRod(origin, tip, 0.006, seeThrough(color)));
			const label = this.addLabel();
			label.sprite.position.copy(tip);
			// One hangs over its place and the other under it, for when both are at the same one.
			label.sprite.center.y = color === BEFORE ? 0 : 1;
			const isSecond = color === FAULT && hasValue && typeof this.fault.value === "number";
			label.write([[isSecond ? `${name}: ${valueText(this.fault, this.fault.value)} on` : name, color]]);
		}
		return () => {};
	}

	/** Make a see-through copy of the skin that some bones move, as it stands now, or null when they move none. */
	bakeSkin(moved, color) {
		const corners = [];
		const point = new THREE.Vector3();
		for (const mesh of this.view.meshes) {
			const {position, strongestBone} = mesh.geometry.attributes;
			let isMoved = () => moved.has(mesh);
			if (mesh.isSkinnedMesh) {
				const chosen = mesh.skeleton.bones.map((entry) => moved.has(entry));
				isMoved = (vertex) => chosen[strongestBone.getX(vertex)];
			}
			const {index} = mesh.geometry;
			const count = index ? index.count : position.count;
			for (let corner = 0; corner < count; corner += 3) {
				const triangle = [0, 1, 2].map((offset) => (index ? index.getX(corner + offset) : corner + offset));
				if (triangle.every(isMoved)) {
					triangle.forEach((vertex) => {
						mesh.getVertexPosition(vertex, point).applyMatrix4(mesh.matrixWorld);
						corners.push(point.x, point.y, point.z);
					});
				}
			}
		}
		if (corners.length === 0) {
			return null;
		}
		const geometry = new THREE.BufferGeometry();
		geometry.setAttribute("position", new THREE.Float32BufferAttribute(corners, 3));
		geometry.computeVertexNormals();
		const material = new THREE.MeshLambertMaterial({
			color, emissive: color, emissiveIntensity: 0.35, transparent: true, opacity: 0.8, depthTest: false, depthWrite: false,
		});
		const ghost = new THREE.Mesh(geometry, material);
		ghost.renderOrder = 3;
		return ghost;
	}

	// The floor ---------------------------------------------------------------------------------

	/** Make the piece of floor at a point that is too low or too high, with the way between the two. */
	makeFloor(fault, bone) {
		const level = fault.floor ?? 0;
		const skin = fault.what === "bone" ? [] : this.skinOf(fault.parts ?? []);
		/** The point the fault is about, as the model stands now. */
		const findPoint = () => {
			let lowest = bone && skin.length === 0 ? placeOf(bone) : null;
			const point = new THREE.Vector3();
			for (const [mesh, vertex] of skin) {
				mesh.getVertexPosition(vertex, point).applyMatrix4(mesh.matrixWorld);
				if (lowest === null || point.y < lowest.y) {
					lowest = point.clone();
				}
			}
			return lowest ?? new THREE.Vector3(0, level + fault.value, 0);
		};
		const worst = findPoint();
		const floor = new THREE.Mesh(new THREE.PlaneGeometry(FLOOR_HALF * 2, FLOOR_HALF * 2), seeThrough(FAULT, 0.3));
		floor.rotation.x = -Math.PI / 2;
		const edge = new THREE.Mesh(new THREE.RingGeometry(0.03, 0.042, 32), seeThrough(FAULT));
		edge.rotation.x = -Math.PI / 2;
		const ball = new THREE.Mesh(new THREE.SphereGeometry(0.016, 16, 12), seeThrough(FAULT));
		const way = new THREE.Group();
		this.root.add(floor, edge, way, ball);
		const label = this.addLabel();
		const limit = fault.range?.find((end) => end !== null) ?? 0;

		return (frame) => {
			const point = fault.series ? findPoint() : worst;
			const value = valueAt(fault, frame);
			const color = pastLimit(fault, value) === 0 ? ALLOWED : FAULT;
			[floor, edge, ball].forEach((mark) => mark.material.color.set(color));
			floor.position.set(point.x, level + LIFT, point.z);
			edge.position.copy(floor.position);
			ball.position.copy(point);
			way.traverse((object) => {
				object.geometry?.dispose();
				object.material?.dispose();
			});
			way.clear();
			// Green as far as is let pass, and the rest in the color of a fault.
			const stop = level + (point.y < level ? Math.max(limit, point.y - level) : Math.min(Math.max(limit, 0), point.y - level));
			const at = (height) => new THREE.Vector3(point.x, height, point.z);
			if (Math.abs(stop - level) > 1e-4) {
				way.add(makeRod(at(level), at(stop), 0.009, seeThrough(ALLOWED)));
			}
			if (Math.abs(point.y - stop) > 1e-4) {
				way.add(makeRod(at(stop), at(point.y), 0.006, seeThrough(FAULT)));
			}
			label.sprite.position.copy(point).setY((point.y + level) / 2);
			label.write(valueLines(fault, value));
		};
	}

	/** Points of the skin that these parts move most, or of all of it without parts, as [mesh, vertex]. */
	skinOf(names) {
		const bones = new Set(names.map((name) => this.view.bones.get(name)));
		const points = [];
		for (const mesh of this.view.meshes) {
			const {position, strongestBone} = mesh.geometry.attributes;
			for (let vertex = 0; vertex < position.count; vertex += 1) {
				if (bones.size === 0 || (mesh.isSkinnedMesh && bones.has(mesh.skeleton.bones[strongestBone.getX(vertex)]))) {
					points.push([mesh, vertex]);
				}
			}
		}
		const stride = Math.ceil(points.length / LOWEST_POINTS);
		return points.filter((_point, index) => index % stride === 0);
	}

	// A foot's way ------------------------------------------------------------------------------

	/** Make the way of a foot over the floor while it is down: a green disk of what is let pass, and the way out of it. */
	makeWay(fault, bone, poseAt) {
		const level = (fault.floor ?? 0) + LIFT;
		const [first, last] = fault.frames;
		// The checker gives the way over the ground, which goes by under a clip that walks on the spot.
		const perFrame = fault.path?.metres_per_frame ?? 0;
		let points = fault.path?.points;
		if (!points) {
			points = [];
			for (let frame = first; frame < last + 0.5; frame += 0.5) {
				poseAt(Math.min(frame, last));
				this.view.root.updateWorldMatrix(true, true);
				const {x, z} = placeOf(bone);
				points.push([Math.min(frame, last), x, z]);
			}
		}
		const way = points.map(([, x, z]) => new THREE.Vector3(x, level, z));
		const [start] = way;
		const limit = fault.range?.[1] ?? 0;
		const ground = new THREE.Group();
		const disk = new THREE.Mesh(new THREE.CircleGeometry(limit, 40), seeThrough(ALLOWED, 0.35));
		const edge = new THREE.Mesh(new THREE.RingGeometry(limit, limit + 0.006, 40), seeThrough(ALLOWED));
		[disk, edge].forEach((mark) => {
			mark.rotation.x = -Math.PI / 2;
			mark.position.copy(start);
		});
		ground.add(disk, edge);
		way.slice(1).forEach((point, index) => {
			if (point.distanceTo(way[index]) > 1e-4) {
				const isPast = point.distanceTo(start) > limit;
				ground.add(makeRod(way[index], point, 0.008, seeThrough(isPast ? FAULT : PLAIN)));
			}
		});
		const from = new THREE.Mesh(new THREE.SphereGeometry(0.016, 16, 12), seeThrough(ALLOWED));
		from.position.copy(start);
		const now = new THREE.Mesh(new THREE.SphereGeometry(0.02, 16, 12), seeThrough(FAULT));
		ground.add(from, now);
		const label = this.addLabel(ground);
		this.root.add(ground);

		return (frame) => {
			const at = THREE.MathUtils.clamp(fault.series ? frame : fault.frame ?? last, points[0][0], points.at(-1)[0]);
			ground.position.set(0, 0, -at * perFrame);
			const after = Math.max(1, points.findIndex(([when]) => when >= at));
			const [before, next] = [points[after - 1][0], points[after]?.[0] ?? at + 1];
			now.position.copy(way[after - 1]).lerp(way[after] ?? way[after - 1], THREE.MathUtils.clamp((at - before) / (next - before), 0, 1));
			const value = valueAt(fault, fault.series ? at : frame);
			now.material.color.set(pastLimit(fault, value) === 0 ? ALLOWED : FAULT);
			label.sprite.position.copy(now.position);
			label.write(valueLines(fault, value));
		};
	}
}
