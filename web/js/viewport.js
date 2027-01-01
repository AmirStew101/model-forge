// The 3D view: loads the versions in use, poses them from the shared clock and draws one or two pictures.

import * as THREE from "three";
import {glbUrl} from "./api.js";
import {balanceOf} from "./balance.js";
import {CameraRig} from "./cameras.js";
import {el, setOff, setPressed, tip, versionName} from "./dom.js";
import {beginStep, endStep} from "./history.js";
import {setMenu} from "./menu.js";
import {poseMenu, propMenu, VIEW_SWITCHES, viewMenu} from "./menus.js";
import {loadModelView} from "./model_view.js";
import {switchReason} from "./off.js";
import {selectParts, togglePart} from "./parts.js";
import {pickThing} from "./picker.js";
import {dragPlaced, endDrag, isPlacing, positionOf, readRows, turnOf} from "./place.js";
import {buildPlacePanel} from "./place_panel.js";
import {activeBone, changePosed, enterSpan, isPosing, setPlaces, snapshot, turnReason} from "./pose.js";
import {PoseHandle, PROP_NAMES} from "./pose_handle.js";
import {buildPosePanel} from "./pose_panel.js";
import {poseWeight} from "./pose_rule.js";
import {placeIn, placeOf} from "./pose_unit.js";
import {copyProp} from "./prop_models.js";
import {placedProp, visibleProps} from "./props.js";
import {activePose, pickedFault, setState, showError, state, toSourceFrame, versionEntry, watch} from "./state.js";
import {TIPS} from "./tips_text.js";

/** The cameras; the description of each is named camera_<name>. */
const CAMERAS = ["free", "front", "behind", "side"];

/** How far the pointer may move between press and release for it to count as a click, in pixels. */
const CLICK_REACH = 4;

/** How near the pointer has to be to a mark of the balance to describe it, in pixels. */
const MARK_REACH = 13;

/** Room kept free around the handle, in pixels: the handle itself and the part it turns. */
const HANDLE_RADIUS = 110;

/** How near a click has to be to a bone's line to pick it while the skeleton shows, in pixels. */
const LINE_REACH = 7;

/** Room kept free between the marks of a picked fault and the edges of the picture, in pixels. The buttons are at the top. */
const FAULT_ROOM = {left: 150, right: 250, top: 90, bottom: 30};

/** Way of the cameras while they do not follow the model. */
const NO_TRAVEL = new THREE.Vector3();

/**
 * Versions in use by address, as {view, progress}. `view` is null while the file is loading, and `progress` is the
 * loaded part from 0 to 1, or null when it is not known.
 */
const loaded = new Map();

/** The renderer, camera and page elements, set by buildViewport. */
let renderer = null;
let rig = null;
let canvasFrame = null;
let panes = [];

/** The handle for posing and placing by hand, and what puts the panel of each in a free place; set by buildViewport. */
let handle = null;
let settlePose = null;
let settlePlace = null;

/** Whether the picture is out of date. Nothing is drawn while it is not. */
let dirty = true;

/** Model the camera was last framed on. */
let framedModel = null;

/** Ask for a new picture on the next turn of the drawing loop. */
function invalidate() {
	dirty = true;
}

/** How far the cameras go with a view's model. */
function cameraTravel(view) {
	return state.follow ? view.getTravel() : NO_TRAVEL;
}

/** The versions to show, left to right, as {entry, clips, address}: its entry in the model, its clips and its file. */
function shownVersions() {
	if (!state.model || state.version === null) {
		return [];
	}
	const shown = [[state.version, state.clips]];
	if (state.compare) {
		shown.unshift([state.otherVersion, state.otherClips]);
	}
	return shown.map(([number, clips]) => {
		const entry = versionEntry(number);
		return {entry, clips, address: glbUrl(state.model.id, entry)};
	});
}

/**
 * Pose every loaded version at the clock and show the props it holds then. The version in view goes through its new
 * timing first and gets the pose made by hand on top, so both show at once from the animation that is already there.
 */
function poseViews() {
	const pose = activePose();
	for (const {entry, address} of shownVersions()) {
		const view = loaded.get(address)?.view;
		if (!view) {
			continue;
		}
		const clock = state.time * state.fps;
		const own = entry.n === state.version;
		const frame = own ? toSourceFrame(clock) : clock;
		// The marks of a fault are made from how the model stands on other frames, so they come before the one that shows.
		view.faultMarks.prepare(own && state.faultView ? pickedFault() : null, (at) => view.setTime(at / state.fps));
		if (own && pose) {
			view.setTime(frame / state.fps, pose.changes, poseWeight(pose.span, frame));
		}
		else {
			view.setTime(frame / state.fps);
		}
		const balance = state.balance ? balanceOf(entry.n) : null;
		view.balance.show(balance?.ran ? balance : null, frame);
		view.faultMarks.show(frame);
		view.showProps(visibleProps(toSourceFrame(clock)), (prop) => copyProp(prop, poseViews));
	}
	placeHandle();
	invalidate();
}

/** Color the selected parts of every loaded version, or on the one in view those at fault while the fault view is on. */
function colorParts() {
	const fault = state.faultView ? pickedFault() : null;
	for (const view of readyViews()) {
		const atFault = view === ownView() && fault?.parts?.length > 0 ? fault.parts : null;
		view.setParts(state.parts, state.tintMesh, atFault);
	}
	invalidate();
}

/** Bring the marks of a fault that was just picked into the picture, clear of the buttons over it. */
function revealFault() {
	const view = state.faultId === null ? undefined : ownView();
	if (view) {
		const travel = cameraTravel(view);
		const size = {width: canvasFrame.clientWidth / shownVersions().length, height: canvasFrame.clientHeight};
		// A gauge on a small part has its size only once it was fitted to the picture.
		rig.drawFrom(travel, (camera) => view.faultMarks.fit(camera, size.height));
		rig.reveal(view.faultMarks.places().map((place) => place.sub(travel)), size, FAULT_ROOM);
	}
}

/** The loaded model of the version in view, or undefined. */
function ownView() {
	const own = shownVersions().find(({entry}) => entry.n === state.version);
	return own && loaded.get(own.address)?.view;
}

/** The part of the view, in pixels, that a panel must leave free around the handle, given where the handle is. */
function clearOf(position) {
	const count = shownVersions().length;
	const width = canvasFrame.clientWidth / count;
	const point = position.clone().project(rig.camera);
	return {
		x: (count - 1) * width + ((point.x + 1) / 2) * width,
		y: ((1 - point.y) / 2) * canvasFrame.clientHeight,
		radius: HANDLE_RADIUS,
	};
}

/** Where parts of the version in view stand now, as {name: place}. */
function placesOf(names) {
	const view = ownView();
	return Object.fromEntries(names.map((name) => [name, placeOf(view.bones.get(name), NO_TRAVEL)]));
}

/** Where the bone being posed stands in a view, or null while none is posed or it cannot be turned. */
function posedPlace(view) {
	const isOff = state.poseMode === "turn" && turnReason() !== null;
	const bone = isPosing() && !isOff ? view.bones.get(activeBone()) : undefined;
	return bone ? placeOf(bone, cameraTravel(view)) : null;
}

/** Where the prop being placed stands in a view, or null while it cannot be seen there. */
function propPlace(view) {
	const {bone, matrix} = placedProp();
	const holder = view.root.visible ? view.bones.get(bone) : undefined;
	const rows = readRows(matrix);
	return holder ? placeIn(holder, positionOf(rows), turnOf(rows), cameraTravel(view)) : null;
}

/** Put the handle on the prop being placed or the bone being posed, or take it away. */
function placeHandle() {
	const view = ownView();
	const isProp = isPlacing();
	let place = null;
	if (view) {
		place = isProp ? propPlace(view) : posedPlace(view);
	}
	if (isProp) {
		handle.show(place, state.placeMode, PROP_NAMES);
	}
	else {
		handle.show(place, state.poseMode);
	}
	if (place && !handle.isDragged() && !state.playing) {
		(isProp ? settlePlace : settlePose)(clearOf(place.position));
	}
	invalidate();
}

/** Start loading a version and pose it when it arrives. */
async function load(address) {
	const entry = {view: null, progress: 0};
	loaded.set(address, entry);
	try {
		const view = await loadModelView(address, (progress) => {
			entry.progress = progress;
			drawPanes();
		});
		// The version may have been left while its file was loading.
		if (loaded.get(address) !== entry) {
			view.dispose();
			return;
		}
		entry.view = view;
	}
	catch (error) {
		console.error(error);
		if (loaded.get(address) === entry) {
			loaded.delete(address);
			showError(new Error("The model file could not be loaded."));
			drawPanes();
		}
		return;
	}

	const {view} = entry;
	view.skeleton.visible = state.skeleton;
	view.setLook(state.page);
	colorParts();
	view.surface.show(state);
	view.setClip(state.clipName);
	poseViews();
	if (framedModel !== state.model.id) {
		framedModel = state.model.id;
		// With the rest pose in it the picture also has room for the next clip when this one crouches.
		const outline = [...view.restOutline, ...view.getOutline(cameraTravel(view))];
		rig.frame(view.bounds.getCenter(new THREE.Vector3()), outline);
	}
	if (view === ownView()) {
		setState({rig: view.describeRig()});
	}
	drawPanes();
}

/** Load the versions now in use and let go of the ones that are not. */
function syncVersions() {
	const wanted = shownVersions().map(({address}) => address);
	for (const [address, entry] of loaded) {
		if (!wanted.includes(address)) {
			loaded.delete(address);
			entry.view?.dispose();
		}
	}
	for (const address of wanted) {
		if (!loaded.has(address)) {
			load(address);
		}
	}
	const own = ownView();
	if (own) {
		setState({rig: own.describeRig()});
		poseViews();
	}
	resize();
	drawPanes();
}

/** The loaded views in use. */
function readyViews() {
	return [...loaded.values()].map((entry) => entry.view).filter(Boolean);
}

/** Text over a pane: how far its file has loaded, or that the clip is missing. Empty when the model shows. */
function paneNote(version, entry) {
	if (entry && !entry.view) {
		const percent = entry.progress === null ? "" : ` ${Math.round(entry.progress * 100)}%`;
		return entry.progress === 1 ? "Preparing" : `Loading${percent}`;
	}
	const hasClip = version.clips.some((clip) => clip.name === state.clipName);
	return state.compare && state.clipName && !hasClip ? "not in this version" : "";
}

/** Write each pane's version label and note, and draw the picture again. */
function drawPanes() {
	const versions = shownVersions();
	panes.forEach((pane, index) => {
		const version = versions[index];
		pane.root.hidden = version === undefined;
		if (version) {
			pane.label.textContent = state.compare ? versionName(version.entry) : "";
			pane.note.textContent = paneNote(version, loaded.get(version.address));
		}
	});
	invalidate();
}

/** Fit the canvas and the camera to the space on the page. */
function resize() {
	const {clientWidth: width, clientHeight: height} = canvasFrame;
	if (width === 0 || height === 0) {
		return;
	}
	renderer.setSize(width, height);
	rig.setAspect(width / Math.max(1, shownVersions().length) / height);
	invalidate();
}

/** Draw the picture if anything in it changed. Called by the one drawing loop. */
export function drawViewport() {
	if (!dirty) {
		return;
	}
	dirty = false;

	const {clientWidth: width, clientHeight: height} = canvasFrame;
	const versions = shownVersions();
	const paneWidth = width / Math.max(1, versions.length);
	renderer.setScissorTest(false);
	renderer.clear();
	renderer.setScissorTest(true);
	versions.forEach(({entry, address}, index) => {
		const view = loaded.get(address)?.view;
		if (view) {
			renderer.setViewport(index * paneWidth, 0, paneWidth, height);
			renderer.setScissor(index * paneWidth, 0, paneWidth, height);
			rig.drawFrom(cameraTravel(view), (camera) => {
				view.faultMarks.fit(camera, height);
				renderer.render(view.scene, camera);
			});
			if (entry.n === state.version && handle.shown) {
				// The handle's own scene stands where the camera thinks it is, so the camera does not travel for it.
				renderer.clearDepth();
				renderer.render(handle.scene, rig.camera);
			}
		}
	});
}

/** Build the buttons for the cameras and the switches of the view. */
function buildViewButtons() {
	const cameras = CAMERAS.map((mode) => {
		const name = `camera_${mode}`;
		const button = el("button", {textContent: TIPS[name].name, dataset: tip(name)});
		button.onclick = () => setState({camera: mode});
		return button;
	});
	const switches = VIEW_SWITCHES.map((name) => {
		const button = el("button", {textContent: TIPS[name].name, dataset: tip(name)});
		button.onclick = () => setState({[name]: !state[name]});
		return button;
	});

	/** Mark the camera in use and which of the switches are on. */
	function drawButtons() {
		cameras.forEach((button, index) => setPressed(button, CAMERAS[index] === state.camera));
		switches.forEach((button, index) => {
			setPressed(button, state[VIEW_SWITCHES[index]]);
			setOff(button, switchReason(VIEW_SWITCHES[index]));
		});
	}

	watch(["camera", "faultId", "faults", ...VIEW_SWITCHES], drawButtons);
	drawButtons();
	return el(
		"div",
		{className: "view-buttons"},
		el("div", {className: "segments", role: "group", "aria-label": "Camera"}, ...cameras),
		...switches,
	);
}

/** Find the picture under the pointer: {index, x, y, width, height}, with x and y in pixels from its top left corner. */
function paneUnder(event) {
	const box = canvasFrame.getBoundingClientRect();
	const width = box.width / Math.max(1, shownVersions().length);
	const across = event.clientX - box.left;
	const index = Math.min(shownVersions().length - 1, Math.max(0, Math.floor(across / width)));
	return {index, x: across - index * width, y: event.clientY - box.top, width, height: box.height};
}

/** Make the function that turns a point of the scene into a place in a picture, in pixels. The point is changed. */
function pictureOf(camera, {width, height}) {
	return (point) => {
		point.project(camera);
		return point.set(((point.x + 1) / 2) * width, ((1 - point.y) / 2) * height, 0);
	};
}

/** Say what a mark of the balance is while the pointer is on it. They are drawn, so the page's own hover misses them. */
function describeMarks() {
	const label = el("span", {className: "handle-label mark-label", hidden: true});
	canvasFrame.append(label);
	canvasFrame.addEventListener("pointermove", (event) => {
		if (!state.balance) {
			label.hidden = true;
			return;
		}
		const pane = paneUnder(event);
		const view = loaded.get(shownVersions()[pane.index]?.address)?.view;
		let name = null;
		if (view) {
			const place = new THREE.Vector3(pane.x, pane.y, 0);
			rig.drawFrom(cameraTravel(view), (camera) => {
				name = view.balance.markNear(place, MARK_REACH, pictureOf(camera, pane));
			});
		}
		label.hidden = name === null;
		if (name !== null) {
			label.textContent = `${TIPS[name].name}: ${TIPS[name].text}`;
			label.style.left = `${pane.index * pane.width + pane.x + 16}px`;
			// Kept inside the view, which would cut it off.
			label.style.top = `${Math.min(pane.y + 10, canvasFrame.clientHeight - label.offsetHeight - 4)}px`;
		}
	});

	/** Take the description away. */
	const hide = () => {
		label.hidden = true;
	};
	canvasFrame.addEventListener("pointerleave", hide);
	// The marks move away from under a pointer that rests.
	watch(["time", "clipName", "version", "balance", "camera"], hide);
}

/**
 * Find what is under the pointer as {part, prop}: the name of a part, which is a bone's line while the skeleton shows or else
 * the skin's bone, and with `withProps` a prop in front of it. Each is null when there is none.
 */
function thingUnder(event, withProps = false) {
	const pane = paneUnder(event);
	const view = loaded.get(shownVersions()[pane.index]?.address)?.view;
	if (!view?.root.visible) {
		return {part: null, prop: null};
	}
	let part = null;
	let prop = null;
	rig.drawFrom(cameraTravel(view), (camera) => {
		if (state.skeleton) {
			part = view.boneNear(new THREE.Vector3(pane.x, pane.y, 0), LINE_REACH, pictureOf(camera, pane));
		}
		if (part === null) {
			const found = pickThing(renderer, view.scene, camera, pane, withProps ? view.props : undefined);
			part = found.bone === undefined ? null : view.boneByNumber(found.bone);
			prop = state.props.find(({id}) => id === found.prop) ?? null;
		}
	});
	invalidate();
	return {part, prop};
}

/** Let clicks select parts, and give the view its menu. Neither happens when the button was used to move the camera. */
function listenForClicks() {
	/** Where the last press was, and whether it was on the handle. */
	let pressed = {x: 0, y: 0, onHandle: false};
	const wasDrag = (event) => Math.hypot(event.clientX - pressed.x, event.clientY - pressed.y) > CLICK_REACH;

	canvasFrame.addEventListener("pointerdown", (event) => {
		pressed = {x: event.clientX, y: event.clientY, onHandle: handle.isHeld()};
	}, true);
	canvasFrame.addEventListener("click", (event) => {
		if (wasDrag(event) || pressed.onHandle) {
			return;
		}
		const {part} = thingUnder(event);
		if (part === null) {
			// A miss while adding parts should not lose those already chosen.
			if (!event.ctrlKey) {
				selectParts([]);
			}
		}
		else if (event.ctrlKey) {
			togglePart(part);
		}
		else {
			selectParts([part]);
		}
	});
	setMenu(canvasFrame, (event) => {
		if (wasDrag(event)) {
			return null;
		}
		// The handle stands for what it turns, also where its rings reach past it.
		const held = isPlacing() ? {part: null, prop: placedProp()} : {part: activeBone(), prop: null};
		const {part, prop} = pressed.onHandle ? held : thingUnder(event, true);
		const reset = () => rig.reset();
		return prop ? propMenu(prop, reset) : viewMenu(reset, part);
	});
}

/** Build the handle for posing and placing, with the label that names the ring or arrow under the pointer. */
function buildHandle() {
	const label = el("span", {className: "handle-label", hidden: true});
	canvasFrame.append(label);

	/** Everything the pose held when the drag began, or the matrix of the prop being placed. */
	let from = null;
	let isProp = false;

	/** Place of the pointer in the picture of the version in view, which is the last one. */
	function toPane(event) {
		const box = canvasFrame.getBoundingClientRect();
		const count = shownVersions().length;
		const width = box.width / count;
		const x = event.clientX - box.left - (count - 1) * width;
		return {x: (x / width) * 2 - 1, y: 1 - ((event.clientY - box.top) / box.height) * 2, button: event.button};
	}

	return new PoseHandle(rig.camera, renderer.domElement, toPane, {
		start: () => {
			rig.controls.enabled = false;
			beginStep();
			setState({playing: false});
			isProp = isPlacing();
			if (isProp) {
				from = placedProp().matrix;
				return;
			}
			enterSpan();
			from = snapshot();
		},
		change: (change) => (isProp ? dragPlaced : changePosed)(from, change),
		end: () => {
			rig.controls.enabled = true;
			if (isProp) {
				endDrag(from);
			}
			endStep();
			placeHandle();
		},
		hover: (name, event) => {
			if (name === null && label.hidden) {
				return;
			}
			label.hidden = name === null;
			if (name === null) {
				invalidate();
				return;
			}
			label.textContent = name;
			const box = canvasFrame.getBoundingClientRect();
			label.style.left = `${event.clientX - box.left + 14}px`;
			label.style.top = `${event.clientY - box.top - 24}px`;
			invalidate();
		},
	});
}

/** Build the view. Throws when the browser has no WebGL. */
export function buildViewport(root) {
	renderer = new THREE.WebGLRenderer({antialias: true});
	renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
	renderer.setClearColor(0x4a4e54);
	renderer.autoClear = false;
	renderer.shadowMap.enabled = true;
	rig = new CameraRig(renderer.domElement, () => {
		invalidate();
		// The panel makes way for the bone wherever the camera shows it.
		if (handle?.shown) {
			placeHandle();
		}
	});

	canvasFrame = el("div", {className: "canvas-frame"}, renderer.domElement);
	panes = [0, 1].map(() => {
		const label = el("span", {className: "pane-label"});
		const note = el("span", {className: "pane-note"});
		return {label, note, root: el("div", {className: "pane", hidden: true}, label, note)};
	});
	const posePanel = el("div", {className: "pose-panel", hidden: true});
	const placePanel = el("div", {className: "pose-panel place-panel", hidden: true});
	const overlays = el("div", {className: "panes"}, ...panes.map((pane) => pane.root));
	root.append(canvasFrame, overlays, posePanel, placePanel);
	// Under them is what the app has to say, see topbar.js.
	root.querySelector(".view-top").prepend(buildViewButtons());
	setMenu(posePanel, poseMenu);
	setMenu(placePanel, () => propMenu(placedProp()));
	setPlaces(placesOf);
	handle = buildHandle();
	settlePose = buildPosePanel(posePanel);
	settlePlace = buildPlacePanel(placePanel);
	describeMarks();

	watch(["model", "version", "compare", "otherVersion"], syncVersions);
	watch(["clips", "otherClips", "clipName"], () => {
		readyViews().forEach((view) => view.setClip(state.clipName));
		poseViews();
		drawPanes();
	});
	watch(["time", "retime", "pose", "propModes", "placing", "balance", "physics"], poseViews);
	watch(["clay", "wireframe"], () => {
		readyViews().forEach((view) => view.surface.show(state));
		invalidate();
	});
	watch(["props"], () => {
		readyViews().forEach((view) => view.followProps(state.props));
		poseViews();
	});
	watch(["parts", "tintMesh", "faultId", "faultView", "faults"], () => {
		colorParts();
		placeHandle();
	});
	watch(["faultId", "faultView", "faults"], poseViews);
	watch(["faultId"], revealFault);
	watch(["posing", "poseMode", "placeMode", "jobs", "pending", "applying", "rig", "follow"], placeHandle);
	watch(["skeleton"], () => {
		for (const view of readyViews()) {
			view.skeleton.visible = state.skeleton;
		}
		invalidate();
	});
	watch(["camera"], () => rig.select());
	watch(["playerDistance"], () => rig.applyPlayer());
	watch(["page"], () => {
		readyViews().forEach((view) => view.setLook(state.page));
		rig.applyPlayer();
		invalidate();
	});
	listenForClicks();
	new ResizeObserver(() => {
		resize();
		placeHandle();
		// A new size empties the canvas, so waiting for the loop would let the page flash.
		drawViewport();
	}).observe(canvasFrame);
}
