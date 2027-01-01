// Which parts hang on which. `bones` is always the model's list of {name, parent}, from the root down.

/** For each of `names` and every part below them, the topmost of `names` that carries it: a Map by part. */
function findLeads(bones, names) {
	const given = new Set(names);
	const leads = new Map();
	// A parent always comes before its children, so one pass reaches the tips.
	for (const {name, parent} of bones) {
		const lead = leads.get(parent) ?? (given.has(name) ? name : undefined);
		if (lead !== undefined) {
			leads.set(name, lead);
		}
	}
	return leads;
}

/** These parts, in their own order, and then every part below them. */
export function withAllBelow(bones, names) {
	return [...new Set([...names, ...findLeads(bones, names).keys()])];
}

/** Every part that is neither one of these nor below one of them. */
export function restOfBody(bones, names) {
	const taken = findLeads(bones, names);
	return bones.map(({name}) => name).filter((name) => !taken.has(name));
}

/** Those of `names` that no other of them carries, in their own order. The rest go along with these. */
export function topsOf(bones, names) {
	const leads = findLeads(bones, names);
	return names.filter((name) => (leads.get(name) ?? name) === name);
}

/** The part that leads `names`: the first of them, or the topmost of them that carries it. Null when there are none. */
export function mainOf(bones, names) {
	return findLeads(bones, names).get(names[0]) ?? names[0] ?? null;
}
