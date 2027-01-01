// The one camera both views share: free orbit, and the fixed places a player would see the model from.

import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {setState, state} from "./state.js";

/** Vertical fields of view in degrees. The player's is the game engine's default. */
const FREE_VIEW_ANGLE = 40;
const PLAYER_VIEW_ANGLE = 75;

/** Direction from the model to each of the player's places. The model faces +Z. */
const PLAYER_DIRECTIONS = {front: [0, 1], behind: [0, -1], side: [1, 0]};

/** Direction from the model to the free camera when a model is first shown. */
const FREE_DIRECTION = new THREE.Vector3(0.75, 0.35, 1).normalize();

/** Part of the picture's half width and half height the model may fill when it is first shown. */
const FREE_FILL = 0.88;

export class CameraRig {
	/** `canvas` takes the mouse. `onMove` is called whenever the picture changes. */
	constructor(canvas, onMove) {
		this.camera = new THREE.PerspectiveCamera(FREE_VIEW_ANGLE, 1, 0.05, 200);
		this.controls = new OrbitControls(this.camera, canvas);
		/** Middle of the model, which the cameras look at. */
		this.middle = new THREE.Vector3(0, 1, 0);
		/** Points of the model that have to be in the picture when it is first shown. */
		this.outline = [];
		/** Where the free camera was left, as {position, target}, or null while it still frames the whole model. */
		this.freePlace = null;
		/** Whether the user has moved the free camera since the model was framed. */
		this.moved = false;
		this.mode = "free";
		/** Whether the mouse holds the camera now. */
		this.held = false;
		this.controls.addEventListener("start", () => {
			this.held = true;
		});
		this.controls.addEventListener("end", () => {
			this.held = false;
		});
		this.controls.addEventListener("change", () => {
			// Moving away from a fixed place makes the view free from there on. A click alone moves nothing.
			if (this.held) {
				this.freePlace = null;
				this.moved = true;
				this.mode = "free";
				setState({camera: "free"});
			}
			onMove();
		});
	}

	/** Take the middle and the outline of a newly opened model and show it from the current camera. */
	frame(middle, outline) {
		this.middle.copy(middle);
		this.outline = outline;
		this.freePlace = null;
		this.moved = false;
		this.apply();
	}

	/** Go back to the free camera with the whole model in the picture. */
	reset() {
		this.freePlace = null;
		this.moved = false;
		setState({camera: "free"});
		this.apply();
	}

	/** Go to the camera chosen in the state. */
	select() {
		// A drag has already moved the camera itself, so there is nothing to apply.
		if (state.camera === this.mode) {
			return;
		}
		if (this.mode === "free" && this.moved) {
			this.freePlace = {position: this.camera.position.clone(), target: this.controls.target.clone()};
		}
		this.apply();
	}

	/** Place the camera for the mode in the state. */
	apply() {
		this.mode = state.camera;
		this.camera.fov = this.mode === "free" ? FREE_VIEW_ANGLE : PLAYER_VIEW_ANGLE;
		if (this.mode !== "free") {
			const [x, z] = PLAYER_DIRECTIONS[this.mode];
			this.camera.position.set(x * state.playerDistance, state.page.eyeHeight, z * state.playerDistance);
			this.controls.target.copy(this.middle);
		}
		else if (this.freePlace) {
			this.camera.position.copy(this.freePlace.position);
			this.controls.target.copy(this.freePlace.target);
		}
		else {
			this.fitOutline();
		}
		this.camera.updateProjectionMatrix();
		this.controls.update();
	}

	/** Take on a changed eye height or distance of the player. The free camera stays. */
	applyPlayer() {
		if (this.mode !== "free") {
			this.apply();
		}
	}

	/** Stand as close as the whole outline allows, with it centered between the edges of the picture. */
	fitOutline() {
		const right = new THREE.Vector3().crossVectors(this.camera.up, FREE_DIRECTION).normalize();
		const up = new THREE.Vector3().crossVectors(FREE_DIRECTION, right);
		const slopeY = Math.tan(THREE.MathUtils.degToRad(FREE_VIEW_ANGLE / 2)) * FREE_FILL;
		const slopeX = slopeY * this.camera.aspect;

		// Along one axis of the picture, a point at `side` and `near` the camera needs
		// |side - shift| <= slope * (distance - near), which gives the shift and distance that just hold every point.
		const fitAxis = (axis, slope) => {
			let high = -Infinity;
			let low = -Infinity;
			for (const point of this.outline) {
				const offset = point.clone().sub(this.middle);
				const near = offset.dot(FREE_DIRECTION);
				high = Math.max(high, near + offset.dot(axis) / slope);
				low = Math.max(low, near - offset.dot(axis) / slope);
			}
			return {distance: (high + low) / 2, shift: (slope * (high - low)) / 2};
		};

		const across = fitAxis(right, slopeX);
		const along = fitAxis(up, slopeY);
		const target = this.controls.target.copy(this.middle);
		target.addScaledVector(right, across.shift).addScaledVector(up, along.shift);
		this.camera.position.copy(target).addScaledVector(FREE_DIRECTION, Math.max(across.distance, along.distance));
	}

	/** Fit the picture to a view's width divided by its height. An untouched free camera frames the model anew. */
	setAspect(aspect) {
		if (aspect === this.camera.aspect) {
			return;
		}
		this.camera.aspect = aspect;
		if (this.mode === "free" && !this.moved && this.outline.length > 0) {
			this.apply();
		}
		this.camera.updateProjectionMatrix();
	}

	/**
	 * Move the free camera along with what it looks at, by just so much that these places come into the picture. `size` is
	 * {width, height} and `room` what has to stay free inside it at each side, both in pixels. A player's camera stays.
	 */
	reveal(places, {width, height}, {left, right, top, bottom}) {
		if (this.mode !== "free" || places.length === 0) {
			return;
		}
		const spots = places.map((place) => {
			const spot = place.clone().project(this.camera);
			return {x: ((spot.x + 1) / 2) * width, y: ((1 - spot.y) / 2) * height};
		});
		const shortfall = (values, low, high) => (
			Math.min(...values) < low ? Math.min(...values) - low : Math.max(0, Math.max(...values) - high)
		);
		const aside = shortfall(spots.map(({x}) => x), left, width - right);
		const along = shortfall(spots.map(({y}) => y), top, height - bottom);
		if (aside === 0 && along === 0) {
			return;
		}
		const distance = this.camera.position.distanceTo(places[0]);
		const perPixel = (2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)) * distance) / height;
		const way = new THREE.Vector3(aside * perPixel, -along * perPixel, 0).applyQuaternion(this.camera.quaternion);
		this.camera.position.add(way);
		this.controls.target.add(way);
		this.moved = true;
		this.controls.update();
	}

	/** Run `draw` with the camera moved by `travel`, so its own place stays the one beside a model that never left. */
	drawFrom(travel, draw) {
		this.camera.position.add(travel);
		this.camera.updateMatrixWorld();
		draw(this.camera);
		this.camera.position.sub(travel);
		this.camera.updateMatrixWorld();
	}
}
