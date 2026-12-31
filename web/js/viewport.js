// The 3D view: loads the versions in use, poses them from the shared clock and draws one or two pictures.

import * as THREE from "three";
import {glbUrl} from "./api.js";
import {balanceOf} from "./balance.js";
import {CameraRig} from "./cameras.js";
import {el, setPressed, tip, versionName} from "./dom.js";
import {setMenu} from "./menu.js";
import {VIEW_SWITCHES, viewMenu} from "./menus.js";
import {loadModelView} from "./model_view.js";
import {selectParts, togglePart} from "./parts.js";
import {pickBone} from "./picker.js";
import {activeBone, changePosed, enterSpan, isPosing, snapshot} from "./pose.js";
import {PoseHandle, placeOf} from "./pose_handle.js";
import {buildPosePanel} from "./pose_panel.js";
import {poseWeight} from "./pose_rule.js";
import {copyProp} from "./prop_models.js";
import {visibleProps} from "./props.js";
import {activePose, setState, showError, state, toSourceFrame, versionEntry, watch} from "./state.js";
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

/** The handle for posing by hand, and what puts its panel in a free place; set by buildViewport. */
let handle = null;
let settlePanel = null;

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
		if (own && pose) {
			view.setTime(frame / state.fps, pose.changes, poseWeight(pose.span, frame));
		}
		else {
			view.setTime(frame / state.fps);
		}
		const balance = state.balance ? balanceOf(entry.n) : null;
		view.balance.show(balance?.ran ? balance : null, frame);
		view.showProps(visibleProps(toSourceFrame(clock)), (prop) => copyProp(prop, poseViews));
	}
	placeHandle();
	invalidate();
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

/** Put the handle on the bone being posed, or take it away. */
function placeHandle() {
	const view = ownView();
	const bone = view && isPosing() ? view.bones.get(activeBone()) : undefined;
	const place = bone ? placeOf(bone, cameraTravel(view)) : null;
	handle.show(place, state.poseMode);
	if (place && !handle.isDragged() && !state.playing) {
		settlePanel(clearOf(place.position));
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
	view.setParts(state.parts, state.tintMesh);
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
			rig.drawFrom(cameraTravel(view), (camera) => renderer.render(view.scene, camera));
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
		switches.forEach((button, index) => setPressed(button, state[VIEW_SWITCHES[index]]));
	}

	watch(["camera", ...VIEW_SWITCHES], drawButtons);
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

/** Find the name of the part under the pointer: a bone's line while the skeleton shows, or else the skin's bone. */
function partUnder(event) {
	const pane = paneUnder(event);
	const view = loaded.get(shownVersions()[pane.index]?.address)?.view;
	if (!view?.root.visible) {
		return null;
	}
	let part = null;
	rig.drawFrom(cameraTravel(view), (camera) => {
		if (state.skeleton) {
			part = view.boneNear(new THREE.Vector3(pane.x, pane.y, 0), LINE_REACH, pictureOf(camera, pane));
		}
		if (part === null) {
			const number = pickBone(renderer, view.scene, camera, pane);
			part = number === null ? null : view.boneByNumber(number);
		}
	});
	invalidate();
	return part;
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
		const part = partUnder(event);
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
	setMenu(canvasFrame, (event) => (wasDrag(event) ? null : viewMenu(() => rig.reset(), partUnder(event))));
}

/** Build the handle for posing, with the label that names the ring or arrow under the pointer. */
function buildHandle() {
	const label = el("span", {className: "handle-label", hidden: true});
	canvasFrame.append(label);

	/** Everything the pose held when the drag began. */
	let from = null;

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
			setState({playing: false});
			enterSpan();
			from = snapshot();
		},
		change: (change) => changePosed(from, change),
		end: () => {
			rig.controls.enabled = true;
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
	const overlays = el("div", {className: "panes"}, ...panes.map((pane) => pane.root));
	root.append(canvasFrame, overlays, buildViewButtons(), posePanel);
	handle = buildHandle();
	settlePanel = buildPosePanel(posePanel);
	describeMarks();

	watch(["model", "version", "compare", "otherVersion"], syncVersions);
	watch(["clips", "otherClips", "clipName"], () => {
		readyViews().forEach((view) => view.setClip(state.clipName));
		poseViews();
		drawPanes();
	});
	watch(["time", "retime", "pose", "propModes", "balance", "physics"], poseViews);
	watch(["clay", "wireframe"], () => {
		readyViews().forEach((view) => view.surface.show(state));
		invalidate();
	});
	watch(["props"], () => {
		readyViews().forEach((view) => view.dropProps());
		poseViews();
	});
	watch(["parts", "tintMesh"], () => {
		readyViews().forEach((view) => view.setParts(state.parts, state.tintMesh));
		placeHandle();
	});
	watch(["posing", "poseMode", "jobs", "pending", "rig", "follow"], placeHandle);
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
