// Small panels that float over the 3D view: they sit in its bottom left corner, can be dragged by their title, stay
// where they were put, and make way for what is being worked on.

import {setPage, state} from "./state.js";

/** Room between a panel and the edges of the view, and around the thing it makes way for, in pixels. */
const GAP = 10;

/** Whether two boxes given as {left, top, width, height} touch. */
function overlap(one, two) {
	return one.left < two.left + two.width && two.left < one.left + one.width
		&& one.top < two.top + two.height && two.top < one.top + one.height;
}

/**
 * Let a panel float. `name` is where its place is kept in the page's settings, as {x, y} from 0 to 1 across the room it
 * has, and `title` is the part it is dragged by. Returns `settle`, to call when the panel's size, the view or what it
 * has to keep clear of has changed; `avoid` is {x, y, radius} in the view's pixels, or null.
 */
export function floatPanel(panel, name, title) {
	/** Where the panel is held while it is dragged, from its top left corner, or null. */
	let held = null;
	let lastAvoid = null;

	/** The room the panel's top left corner can move in. */
	function room() {
		const view = panel.parentElement;
		return {
			width: Math.max(0, view.clientWidth - panel.offsetWidth - 2 * GAP),
			height: Math.max(0, view.clientHeight - panel.offsetHeight - 2 * GAP),
		};
	}

	/** Put the panel's corner at a place in the room. */
	function put(left, top) {
		panel.style.left = `${GAP + left}px`;
		panel.style.top = `${GAP + top}px`;
	}

	/** Go to the kept place, or to the nearest free one when that would cover what has to stay clear. */
	function settle(avoid = lastAvoid) {
		lastAvoid = avoid;
		if (held || panel.hidden) {
			return;
		}
		const {width, height} = room();
		const {x, y} = state.page.floating[name] ?? {x: 0, y: 1};
		const wanted = {left: x * width, top: y * height};
		const clear = avoid && {
			left: avoid.x - avoid.radius,
			top: avoid.y - avoid.radius,
			width: 2 * avoid.radius,
			height: 2 * avoid.radius,
		};
		const covers = ({left, top}) => clear && overlap(
			{left: GAP + left, top: GAP + top, width: panel.offsetWidth, height: panel.offsetHeight},
			clear,
		);
		const places = [{left: 0, top: height}, {left: width, top: height}, {left: width, top: 0}, {left: 0, top: 0}];
		if (clear) {
			// Right beside what has to stay clear, on each of its sides.
			const beside = [
				{...wanted, left: clear.left - GAP - panel.offsetWidth},
				{...wanted, left: clear.left + clear.width - GAP},
				{...wanted, top: clear.top - GAP - panel.offsetHeight},
				{...wanted, top: clear.top + clear.height - GAP},
			];
			places.push(...beside.filter(({left, top}) => left >= 0 && left <= width && top >= 0 && top <= height));
		}
		const distance = ({left, top}) => Math.hypot(left - wanted.left, top - wanted.top);
		places.sort((one, two) => distance(one) - distance(two));
		const place = [wanted, ...places].find((candidate) => !covers(candidate)) ?? wanted;
		put(place.left, place.top);
	}

	title.addEventListener("pointerdown", (event) => {
		if (event.button === 0 && !event.target.closest("button")) {
			event.preventDefault();
			title.setPointerCapture(event.pointerId);
			held = {x: event.clientX - panel.offsetLeft, y: event.clientY - panel.offsetTop};
		}
	});
	title.addEventListener("pointermove", (event) => {
		if (held) {
			const {width, height} = room();
			const left = Math.min(width, Math.max(0, event.clientX - held.x - GAP));
			const top = Math.min(height, Math.max(0, event.clientY - held.y - GAP));
			put(left, top);
			held.place = {x: width > 0 ? left / width : 0, y: height > 0 ? top / height : 0};
		}
	});
	title.addEventListener("lostpointercapture", () => {
		const place = held?.place;
		held = null;
		if (place) {
			setPage({floating: {...state.page.floating, [name]: place}});
			settle();
		}
	});
	return settle;
}
