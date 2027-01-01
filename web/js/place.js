// Placing a prop by hand: turning and moving it on its bone. Every change is kept on the prop at once.
//
// A prop's matrix is its place on the bone, as four rows. What the numbers show is how it differs from where it was when
// placing started, in the prop's own axes for a turn and in the bone's for a move.

import {Euler, Matrix4, Quaternion, Vector3} from "three";
import {addPlaceStep} from "./history.js";
import {placeReason} from "./off.js";
import {placedProp, putMatrix, showMatrix} from "./props.js";
import {setState, state} from "./state.js";

/** Order in which the three turns shown as numbers are put together. */
const TURN_ORDER = "XYZ";

const DEGREE = Math.PI / 180;

/** The unit vector of each axis. */
const AXES = {x: new Vector3(1, 0, 0), y: new Vector3(0, 1, 0), z: new Vector3(0, 0, 1)};

/** Read four rows as a matrix of three.js. */
export const readRows = (rows) => new Matrix4().set(...rows.flat());

/** Write a matrix as four rows. */
function writeRows({elements}) {
	const rows = [0, 1, 2].map((row) => [0, 4, 8, 12].map((column) => elements[column + row]));
	return [...rows, [0, 0, 0, 1]];
}

/** How a matrix is turned, whatever its scale is. */
export function turnOf(matrix) {
	const turn = new Quaternion();
	matrix.decompose(new Vector3(), turn, new Vector3());
	return turn;
}

/** Where a matrix puts the middle of a thing. */
export const positionOf = (matrix) => new Vector3().setFromMatrixPosition(matrix);

/** Whether a prop is being placed and its handle can show. */
export function isPlacing() {
	const prop = placedProp();
	return prop !== undefined && placeReason(prop) === null;
}

/** Start placing a prop. One that is being placed already goes on from where it was. */
export function startPlacing(prop) {
	if (state.placing?.id !== prop.id) {
		setState({placing: {id: prop.id, from: prop.matrix}, posing: false, playing: false});
	}
}

/** End placing. The prop stays where it is now. */
export function stopPlacing() {
	setState({placing: null});
}

/** Turn a place by `turn` in the thing's own axes, about its own middle, and move it by `move` in the bone's. */
function change(rows, {turn = new Quaternion(), move = new Vector3()}) {
	const before = readRows(rows);
	const position = positionOf(before).add(move);
	const own = turnOf(before);
	const around = own.clone().multiply(turn).multiply(own.clone().invert());
	return writeRows(new Matrix4().makeRotationFromQuaternion(around).multiply(before).setPosition(position));
}

/** Show the prop being placed one drag further than it was at `from`, its matrix when the drag began. */
export function dragPlaced(from, further) {
	showMatrix(state.placing.id, change(from, further));
}

/** Keep what a drag that began at `from` has come to. */
export function endDrag(from) {
	const {id, matrix} = placedProp();
	if (JSON.stringify(matrix) !== JSON.stringify(from)) {
		addPlaceStep(id, from, matrix);
		putMatrix(id, matrix);
	}
}

/** Put the prop being placed somewhere else, as one step. */
function put(matrix) {
	const before = placedProp().matrix;
	showMatrix(state.placing.id, matrix);
	endDrag(before);
}

/** How the prop differs from where it was when placing started, as {turn: Quaternion, move: Vector3}. */
function changeSoFar() {
	const from = readRows(state.placing.from);
	const now = readRows(placedProp().matrix);
	const move = positionOf(now).sub(positionOf(from));
	const own = turnOf(from);
	const around = turnOf(now.setPosition(0, 0, 0).multiply(from.setPosition(0, 0, 0).invert()));
	return {turn: own.clone().invert().multiply(around).multiply(own), move};
}

/** That difference as numbers {x, y, z}: degrees for "turn", the model's units for "move". */
export function placeNumbers(mode) {
	const {turn, move} = changeSoFar();
	if (mode === "move") {
		return move;
	}
	const {x, y, z} = new Euler().setFromQuaternion(turn, TURN_ORDER);
	return {x: x / DEGREE, y: y / DEGREE, z: z / DEGREE};
}

/** Set one of those numbers. */
export function setPlaceNumber(mode, axis, value) {
	const numbers = {...placeNumbers(mode), [axis]: value};
	const so = changeSoFar();
	if (mode === "move") {
		so.move.set(numbers.x, numbers.y, numbers.z);
	}
	else {
		so.turn.setFromEuler(new Euler(numbers.x * DEGREE, numbers.y * DEGREE, numbers.z * DEGREE, TURN_ORDER));
	}
	put(change(state.placing.from, so));
}

/** Turn or move the prop a little further about or along one axis, as the ring or the arrow of that color does. */
export function nudgePlaced(mode, axis, distance) {
	const further = mode === "move"
		? {move: AXES[axis].clone().multiplyScalar(distance)}
		: {turn: new Quaternion().setFromAxisAngle(AXES[axis], distance * DEGREE)};
	put(change(placedProp().matrix, further));
}

/** Put the prop back where it was when placing started. */
export function putBack() {
	put(state.placing.from);
}

/** Whether the prop is where it was when placing started. */
export function isWhereItWas() {
	return JSON.stringify(placedProp().matrix) === JSON.stringify(state.placing.from);
}
