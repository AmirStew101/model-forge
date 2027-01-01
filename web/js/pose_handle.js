// The handle on the bone being posed or the prop being placed: rings to turn it in its own axes, or arrows to move it in
// those of what it hangs on.

import {Object3D, Scene} from "three";
import {TransformControls} from "three/addons/controls/TransformControls.js";
import {ownTurn, wayInParent} from "./pose_unit.js";

const LETTERS = {X: "X", Y: "Y", Z: "Z"};

/** What turning about each of a bone's own axes is called, and the arrows' names. */
const BONE_NAMES = {turn: {X: "Bend", Y: "Twist", Z: "Side"}, move: LETTERS};

/** The same for a prop, which has no bend or twist. */
export const PROP_NAMES = {turn: LETTERS, move: LETTERS};

/** Parts of the three.js handle that are not wanted: turning about the view, and moving in a plane or freely. */
const UNWANTED = new Set(["E", "XYZE", "XY", "YZ", "XZ", "XYZ"]);

/** Size of the handle beside the usual one of three.js. */
const SIZE = 0.75;

export class PoseHandle {
	/**
	 * `camera` and `canvas` are the view's. `toPane` turns a pointer event into {x, y, button}, from -1 to 1 across the
	 * picture the handle is in. `events` holds start(), change({turn} or {move}), end(), and hover(name, event), whose
	 * name is null when the pointer is on no ring or arrow.
	 */
	constructor(camera, canvas, toPane, events) {
		this.events = events;
		/** The handle has a scene of its own, drawn over the model. */
		this.scene = new Scene();
		/** Stands where the bone is; three.js turns and moves it, and what it did is passed on. */
		this.stand = new Object3D();
		this.controls = new TransformControls(camera, canvas);
		this.controls.setSpace("local");
		this.controls.setSize(SIZE);
		// Its own way of reading the pointer takes the whole canvas for one picture.
		this.controls._getPointer = toPane;
		const helper = this.controls.getHelper();
		const unwanted = [];
		helper.traverse((object) => {
			if (UNWANTED.has(object.name)) {
				unwanted.push(object);
			}
		});
		unwanted.forEach((object) => object.removeFromParent());
		this.scene.add(this.stand, helper);
		this.mode = "turn";
		this.names = BONE_NAMES;
		this.shown = false;

		/** The bone's place when the drag began, with the stand's own position and quaternion, or null. */
		this.from = null;
		this.controls.addEventListener("dragging-changed", ({value}) => {
			if (value) {
				this.from = {
					...this.place,
					position: this.stand.position.clone(),
					quaternion: this.stand.quaternion.clone(),
				};
				events.start();
			}
			else {
				this.from = null;
				events.end();
			}
		});
		this.controls.addEventListener("objectChange", () => events.change(this.readDrag()));
		// A press that the system takes away, as when another window comes up, ends the drag too.
		canvas.addEventListener("lostpointercapture", () => {
			if (this.isDragged()) {
				this.controls.pointerUp(null);
			}
		});
		canvas.addEventListener("pointermove", (event) => {
			events.hover(this.isHeld() ? this.names[this.mode][this.controls.axis] : null, event);
		});
	}

	/** Whether the pointer is on the handle or dragging it. */
	isHeld() {
		return this.shown && this.controls.axis !== null;
	}

	/** Whether the handle is being dragged. */
	isDragged() {
		return this.from !== null;
	}

	/** What the drag has done so far: {turn} in the bone's own axes or {move} in its parent's, in the model's units. */
	readDrag() {
		if (this.mode === "turn") {
			return {turn: ownTurn(this.from, this.from.quaternion.clone().invert().multiply(this.stand.quaternion))};
		}
		return {move: wayInParent(this.from, this.stand.position.clone().sub(this.from.position))};
	}

	/**
	 * Stand at a bone or a prop. `place` is as placeOf in pose_unit.js gives it; null hides the handle. `names` is what the
	 * rings and arrows are called. A handle being dragged stays with the mouse.
	 */
	show(place, mode, names = BONE_NAMES) {
		if (this.isDragged()) {
			return;
		}
		this.shown = place !== null;
		if (!place) {
			this.controls.detach();
			this.controls.axis = null;
			this.events.hover(null);
			return;
		}
		this.place = place;
		this.mode = mode;
		this.names = names;
		this.stand.position.copy(place.position);
		this.stand.quaternion.copy(mode === "turn" ? place.quaternion : place.parent);
		this.stand.updateMatrixWorld();
		this.controls.setMode(mode === "turn" ? "rotate" : "translate");
		this.controls.attach(this.stand);
	}
}
