// Turning and moving several parts as one: what each of them has to do for all to keep their places to the main one.
//
// Only the top parts of a selection are given here. What hangs on them is carried along by the skeleton itself. A part's
// place has its parent's whole transform, because a parent can be mirrored, or scaled more one way than another.

import {Matrix3, Matrix4, Quaternion, Vector3} from "three";

const WHOLE = new Vector3(1, 1, 1);

/** How far two parents' scales may differ in shape for a turn to fit both, as a part of the scale. */
const SAME_SHAPE = 1e-4;

/**
 * The place of a bone, moved back by `travel`: {position, quaternion, parent, mirrored} as the scene sees them, where
 * `parent` is how its parent is turned and `mirrored` whether it is turned inside out; and {inParent, at, turned}, its
 * parent's transform and the bone's own place and turn in it.
 */
export function placeOf(bone, travel) {
	return placeIn(bone.parent, bone.position, bone.quaternion, travel);
}

/** The same for anything that hangs on `holder` at `at`, turned by `turned`. */
export function placeIn(holder, at, turned, travel) {
	holder.updateWorldMatrix(true, false);
	const inParent = holder.matrixWorld.clone();
	const position = new Vector3();
	const quaternion = new Quaternion();
	const inScene = inParent.clone().multiply(new Matrix4().compose(at, turned, WHOLE));
	inScene.decompose(position, quaternion, new Vector3());
	return {
		position: position.sub(travel),
		quaternion,
		parent: holder.getWorldQuaternion(new Quaternion()),
		mirrored: inParent.determinant() < 0,
		inParent,
		at: at.clone(),
		turned: turned.clone(),
	};
}

/** Bring a turn in the axes the scene shows at a place into the bone's own. They differ only under a mirrored parent. */
export function ownTurn({mirrored}, {x, y, z, w}) {
	return mirrored ? new Quaternion(x, -y, -z, w) : new Quaternion(x, y, z, w);
}

/** Bring a way through the scene into the frame of a place's parent, which the bone's position is in. */
export function wayInParent({inParent}, way) {
	return way.clone().applyMatrix3(new Matrix3().setFromMatrix4(inParent).invert());
}

/**
 * Whether these places can turn as one. What turns a part under one parent is a turn under another only when the two
 * parents' scales have the same shape: a round thing under one is not squashed under the other.
 */
export function canTurnAsOne(places) {
	const [first, ...others] = Object.values(places);
	return others.every(({inParent}) => {
		const {elements} = inParent.clone().invert().multiply(first.inParent);
		const axes = [0, 4, 8].map((start) => new Vector3(elements[start], elements[start + 1], elements[start + 2]));
		const size = axes[0].lengthSq();
		const pairs = [[0, 1], [0, 2], [1, 2]];
		return axes.every((axis) => Math.abs(axis.lengthSq() - size) < SAME_SHAPE * size)
			&& pairs.every(([one, two]) => Math.abs(axes[one].dot(axes[two])) < SAME_SHAPE * size);
	});
}

/**
 * Turn the main part by `turn` in its own axes, about its own joint, or move it by `move` in its parent's, and take the
 * others along. `places` holds the place of each part by name. Returns the same for each: {turn, move} by name.
 */
export function moveAsOne(places, main, {turn = new Quaternion(), move = new Vector3()}) {
	const {inParent, at, turned} = places[main];
	// What happens to the main part, as one change of everything in the scene.
	const before = new Matrix4().compose(at, turned, WHOLE);
	const after = new Matrix4().compose(at.clone().add(move), turned.clone().multiply(turn), WHOLE);
	const change = inParent.clone().multiply(after).multiply(before.invert()).multiply(inParent.clone().invert());

	const further = {};
	for (const [name, place] of Object.entries(places)) {
		if (name === main) {
			further[name] = {turn: turn.clone(), move: move.clone()};
			continue;
		}
		// The same change, seen from the part's own parent.
		const own = place.inParent.clone().invert().multiply(change).multiply(place.inParent);
		const around = new Quaternion().setFromRotationMatrix(new Matrix4().extractRotation(own));
		further[name] = {
			turn: place.turned.clone().invert().multiply(around).multiply(place.turned),
			move: place.at.clone().applyMatrix4(own).sub(place.at),
		};
	}
	return further;
}
