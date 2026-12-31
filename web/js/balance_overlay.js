// Draws the balance of a clip into a model's scene: the center of mass, what holds it up, its path and its jumps.

import * as THREE from "three";
import {levelAt, nearestSample, sampleAt} from "./balance.js";

const COLORS = {mass: 0xffd24a, pressure: 0x5ab4ff, arc: 0xc08cff};

/** Color of the area that holds the body up, by how well it does. */
const LEVEL_COLORS = {held: 0x5fd07a, leaning: 0xffb03a, falling: 0xff5a4f};

/** Radius of the ball at the center of mass and of the dots on the floor, in meters. */
const BALL_RADIUS = 0.045;
const DOT_RADIUS = 0.028;

/** How far over the floor the flat things are drawn, so the floor does not cover them. */
const LIFT = 0.006;

const GRAVITY = 9.81;

/** Points drawn along the arc of one jump. */
const ARC_POINTS = 24;

/** Make a material that shows through the model. */
function seeThrough(Material, color, opacity = 1) {
	return new Material({color, opacity, transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide});
}

/** Make a flat mark for the floor out of a shape. */
function makeMark(shape, color) {
	const dot = new THREE.Mesh(shape, seeThrough(THREE.MeshBasicMaterial, color));
	dot.rotation.x = -Math.PI / 2;
	return dot;
}

/** Make a line without points yet. */
function makeLine(color, opacity) {
	return new THREE.Line(new THREE.BufferGeometry(), seeThrough(THREE.LineBasicMaterial, color, opacity));
}

/** Give a line or shape new points. */
function setPoints(object, points) {
	object.geometry.dispose();
	object.geometry = new THREE.BufferGeometry().setFromPoints(points);
}

export class BalanceOverlay {
	constructor(scene) {
		this.root = new THREE.Group();
		this.root.visible = false;
		const ballShape = new THREE.SphereGeometry(BALL_RADIUS, 20, 14);
		this.ball = new THREE.Mesh(ballShape, seeThrough(THREE.MeshBasicMaterial, COLORS.mass));
		this.drop = makeLine(COLORS.mass, 0.6);
		// Told apart by shape as well as by color: a full disk, and a square on its corner with a hole.
		this.point = makeMark(new THREE.CircleGeometry(DOT_RADIUS, 20), COLORS.mass);
		this.pressure = makeMark(new THREE.RingGeometry(DOT_RADIUS * 0.7, DOT_RADIUS * 1.5, 4), COLORS.pressure);
		this.area = new THREE.Mesh(new THREE.BufferGeometry(), seeThrough(THREE.MeshBasicMaterial, LEVEL_COLORS.held, 0.3));
		this.edge = new THREE.LineLoop(new THREE.BufferGeometry(), seeThrough(THREE.LineBasicMaterial, LEVEL_COLORS.held));
		this.path = makeLine(COLORS.mass, 0.45);
		this.arcs = new THREE.Group();
		this.root.add(this.area, this.edge, this.path, this.arcs, this.drop, this.point, this.pressure, this.ball);
		this.root.children.forEach((object, order) => {
			object.renderOrder = 2 + order;
			object.frustumCulled = false;
		});
		scene.add(this.root);
		/** The measurement being drawn, or null. */
		this.result = null;
	}

	/** Draw a measurement at a frame, or nothing when `result` is null. */
	show(result, frame) {
		this.root.visible = result !== null;
		if (!result) {
			return;
		}
		if (result !== this.result) {
			this.result = result;
			setPoints(this.path, result.com.map((point, index) => this.place(point, index)));
			this.drawArcs();
		}
		this.drawAt(frame);
	}

	/** Put a measured point where it is on the page, whose model plays in place and does not travel as in the game. */
	place([x, y, z], index) {
		const [across, along] = this.result.travel?.offset[index] ?? [0, 0];
		return new THREE.Vector3(x - across, y, z - along);
	}

	/** Put a measured point of the floor where it is on the page. */
	placeOnFloor([x, z], index) {
		return this.place([x, this.result.floor + LIFT, z], index);
	}

	/** Draw everything that changes from frame to frame. */
	drawAt(frame) {
		const {com, support, floor, pressure_point: pressures} = this.result;
		const {index, share} = sampleAt(this.result, frame);
		const mass = this.place(com[index], index);
		if (share > 0) {
			mass.lerp(this.place(com[index + 1], index + 1), share);
		}
		const below = mass.clone().setY(floor + LIFT);
		this.ball.position.copy(mass);
		this.point.position.copy(below);
		setPoints(this.drop, [mass, below]);

		const nearest = nearestSample(this.result, frame);
		const pressure = pressures?.[nearest] ?? null;
		this.pressure.visible = pressure !== null;
		if (pressure) {
			this.pressure.position.copy(this.placeOnFloor(pressure, nearest));
		}
		this.drawSupport((support[nearest] ?? []).map((point) => this.placeOnFloor(point, nearest)), nearest);
	}

	/** Draw the area that holds the body up, given by its corners; it can also be a line or a single point. */
	drawSupport(corners, sample) {
		const color = LEVEL_COLORS[levelAt(this.result, sample) ?? "held"];
		this.area.material.color.set(color);
		this.edge.material.color.set(color);

		let outline = corners;
		if (corners.length === 1) {
			// One point alone would not show, so it gets a short line through it.
			const [only] = corners;
			outline = [only.clone().setX(only.x - DOT_RADIUS), only.clone().setX(only.x + DOT_RADIUS)];
		}
		this.edge.visible = corners.length > 0;
		setPoints(this.edge, outline);

		const triangles = [];
		for (let corner = 2; corner < corners.length; corner += 1) {
			triangles.push(corners[0], corners[corner - 1], corners[corner]);
		}
		this.area.visible = triangles.length > 0;
		setPoints(this.area, triangles);
	}

	/** Find the mark near a place in the picture, as the name of its description, or null. */
	markNear(place, reach, toPicture) {
		const marks = [["balance_ball", this.ball], ["balance_pressure", this.pressure], ["balance_point", this.point]];
		const found = this.root.visible && marks.find(([, mark]) => (
			mark.visible && toPicture(mark.getWorldPosition(new THREE.Vector3())).distanceTo(place) < reach
		));
		return found ? found[0] : null;
	}

	/** Draw the arc a thrown body would follow through each jump, from where and when it leaves to where it lands. */
	drawArcs() {
		this.arcs.children.forEach((line) => {
			line.geometry.dispose();
			line.material.dispose();
		});
		this.arcs.clear();
		for (const {start, end} of this.result.flight) {
			const line = makeLine(COLORS.arc);
			setPoints(line, this.arcPoints(start, end));
			line.frustumCulled = false;
			line.renderOrder = 3;
			this.arcs.add(line);
		}
	}

	/** Points of the arc between two frames. */
	arcPoints(start, end) {
		const {com, fps, speed} = this.result;
		const from = new THREE.Vector3(...com[nearestSample(this.result, start)]);
		const to = new THREE.Vector3(...com[nearestSample(this.result, end)]);
		const seconds = (end - start) / (fps * speed);
		const points = [];
		for (let step = 0; step <= ARC_POINTS; step += 1) {
			const share = step / ARC_POINTS;
			const point = from.clone().lerp(to, share);
			// Over the straight line between its ends a thrown body rises by g/2 * t * (T - t).
			point.y += (GRAVITY / 2) * seconds * seconds * share * (1 - share);
			points.push(this.place(point.toArray(), nearestSample(this.result, start + (end - start) * share)));
		}
		return points;
	}
}
