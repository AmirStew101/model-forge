// The time map of a retimed clip, as backend/time_map.py has it.
//
// A map is a list of [old, new] frame pairs, both rising, that starts with [0, 0]. Between two pairs time runs in a
// straight line; after the last one frames keep their distance to it.

/** Where a frame of the original clip lands in the retimed one. */
export function mapFrame(points, frame) {
	const index = points.findIndex(([from]) => from >= frame);
	if (index === -1) {
		const [from, to] = points.at(-1);
		return to + frame - from;
	}
	if (index === 0) {
		return frame;
	}
	const [fromBefore, toBefore] = points[index - 1];
	const [fromAfter, toAfter] = points[index];
	return toBefore + ((frame - fromBefore) * (toAfter - toBefore)) / (fromAfter - fromBefore);
}

/** Which frame of the original clip plays at a frame of the retimed one. */
export function unmapFrame(points, frame) {
	return mapFrame(points.map(([from, to]) => [to, from]), frame);
}

/** Leave out the pairs that change nothing about the map, except those whose old frame `keep` holds on to. */
export function simplify(points, keep = () => false) {
	const kept = [points[0]];
	for (let index = 1; index < points.length; index += 1) {
		const [from, to] = points[index];
		const [fromBefore, toBefore] = kept.at(-1);
		const [fromAfter, toAfter] = points[index + 1] ?? [from + 1, to + 1];
		const straight = (from - fromBefore) * (toAfter - toBefore) === (to - toBefore) * (fromAfter - fromBefore);
		if (!straight || keep(from)) {
			kept.push([from, to]);
		}
	}
	return kept;
}

/**
 * Move the pair with old frame `from` to the new frame `target`, but never onto or past its neighbors. With `ripple`
 * everything after it moves along, so only the pair before it is in the way.
 */
export function movePoint(points, from, target, ripple) {
	const index = points.findIndex(([old]) => old === from);
	const lowest = points[index - 1][1] + 1;
	const highest = ripple ? Infinity : (points[index + 1]?.[1] ?? Infinity) - 1;
	const distance = Math.min(highest, Math.max(lowest, target)) - points[index][1];
	return points.map(([old, to], position) => {
		const moves = position === index || (ripple && position > index);
		return [old, moves ? to + distance : to];
	});
}

/**
 * Add a pair at a new frame, so the motion there can be moved or held. Old frames are whole too, so inside a stretched
 * span the motion may shift by less than a frame. Returns {points, from}; `from` is null when there is no room.
 */
export function addPoint(points, frame) {
	const existing = points.find(([, to]) => to === frame);
	if (existing) {
		return {points, from: existing[0]};
	}
	const from = Math.round(unmapFrame(points, frame));
	const after = points.findIndex(([, to]) => to > frame);
	if (after < 1 || from <= points[after - 1][0] || from >= points[after][0]) {
		return {points, from: null};
	}
	return {points: points.toSpliced(after, 0, [from, frame]), from};
}
