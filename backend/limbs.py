"""Find a model's arms and legs by the names of its bones and by which bone hangs under which."""
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from backend.common import ForgeError
from backend.glb import Glb

WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
SIDES = {"l": "L", "left": "L", "r": "R", "right": "R"}
SIDE_NAMES = {"L": "Left", "R": "Right"}
# What some programs write before every bone's name. The first marks the bones that move the skin.
DEFORM = "def"
PREFIXES = (DEFORM, "mixamorig")
# A bone is a part of a limb only when nothing but these words, its side and a prefix is in its name.
# A helper's name always holds something more, such as "twist" or "ik".
PARTS = {
    "upperarm": "upper", "forearm": "fore", "lowerarm": "fore", "hand": "hand",
    "thigh": "hip", "upperleg": "hip", "upleg": "hip", "shin": "knee", "calf": "knee", "lowerleg": "knee",
    "foot": "ankle", "toe": "toe", "toes": "toe", "toebase": "toe", "ball": "toe",
}
# Names that say less, used when the side has no bone with a fuller name for that part.
SHORT_PARTS = {"arm": "upper", "leg": "knee"}
ARM = ("upper", "fore", "hand")
LEG = ("hip", "knee", "ankle")
# The fingers from the thumb's side outward, and what may stand before a finger's name.
FINGERS = ("index", "middle", "ring", "pinky", "little")
THUMB = "thumb"
FINGER_PREFIXES = ("hand", "finger", "f")
JOINTS = {"proximal": 1, "intermediate": 2, "distal": 3}
FINGER_BONES = (1, 2, 3)
LEAST_FINGERS = 2
# The checker takes the way a knee hinges from its bend in the rest pose, so a straight leg gives it no more than the
# rounding of the file. In degrees: numbers as a GLB stores them, and even places rounded to a tenth of a millimetre,
# bend a straight leg by a few hundredths at most.
LEAST_KNEE_BEND = 0.1
# How far the rest bend may point away from the toes: past half a right angle it lies more to the side than ahead.
MOST_KNEE_ASIDE = 45
# What reading a file that is not built as a GLB should be can end in.
ODD_FILE = (ForgeError, LookupError, TypeError, ValueError, AttributeError)


def limbs_of(glb: Path) -> dict[str, Any]:
    """The arms and legs of a GLB: `arms` and `legs` as the checker's config has them, `parts` and `counts`.

    `counts` has every arm and leg found, as `legs_checked` the legs that the checker can measure, and as
    `knees_checked` those whose knees it can judge too: all of them or none, because its config has one rule for all
    knees. It measures a foot by its toe and its skin, so a leg without them is not in `legs`; nor is an arm without
    two whole fingers in `arms`. In a file that is not built as it should be, only what is sure is found.
    """
    try:
        parents, places = read_bones(glb)
    except ODD_FILE:
        parents, places = {}, {}
    found = limbs_in(parents)
    if found["legs"]:
        skinned = skinned_bones(glb)
        found["legs"] = [leg for leg in found["legs"] if skinned.intersection(leg["sole"])]
    legs = found["legs"]
    can_judge = all(shows_its_hinge(leg, places) for leg in legs)
    found["counts"].update(legs_checked=len(legs), knees_checked=len(legs) if can_judge else 0)
    return found


def has_skin(glb: Path) -> bool:
    """Whether a GLB has a mesh that follows bones, which is what the checker measures."""
    with Glb(glb) as opened:
        doc = opened.doc
    try:
        meshes = [doc["meshes"][node["mesh"]] for node in doc["nodes"] if "mesh" in node and "skin" in node]
        return any("JOINTS_0" in primitive["attributes"] for mesh in meshes for primitive in mesh["primitives"])
    except ODD_FILE:
        return False


def skinned_bones(glb: Path) -> set[str]:
    """The bones that some of a GLB's skin is sure to follow most. Skin that cannot be read says nothing."""
    found = set()
    with Glb(glb) as opened:
        doc = opened.doc
        for node in doc["nodes"]:
            if "mesh" not in node or "skin" not in node:
                continue
            try:
                bones = doc["skins"][node["skin"]]["joints"]
                for primitive in doc["meshes"][node["mesh"]]["primitives"]:
                    found |= followed_most(opened, primitive["attributes"], bones)
            except ODD_FILE:
                continue
    return found


def followed_most(opened: Glb, attributes: dict[str, int], bones: list[int]) -> set[str]:
    """The names of the bones, given by their node numbers, that the vertices of one piece of skin follow most."""
    try:
        joints = opened.read(attributes["JOINTS_0"]).astype(int)
        weights = opened.read(attributes["WEIGHTS_0"])
        followed = np.unique(joints[np.arange(len(joints)), weights.argmax(axis=1)])
        return {opened.doc["nodes"][bones[joint]].get("name") for joint in followed if joint < len(bones)}
    except ODD_FILE:
        return set()


def read_bones(glb: Path) -> tuple[dict[str, str | None], dict[str, np.ndarray]]:
    """Each bone of a GLB's skins with the bone it hangs under, or None, and where each is in the rest pose.

    A bone comes before those under it. A name that several nodes share is left out, because it does not say which of
    them is meant. So is a node that is said to hang under more than one, with all that is under it, because its place
    is not sure; that also leaves out nodes that hang under each other in a circle.
    """
    with Glb(glb) as opened:
        doc = opened.doc
    nodes = doc.get("nodes", [])
    uses = Counter(node.get("name") for node in nodes)
    claims = Counter(child for node in nodes for child in node.get("children", []))
    joints = {joint for skin in doc.get("skins", []) for joint in skin["joints"]}
    parents: dict[str, str | None] = {}
    places = {}
    waiting = [(number, None, np.eye(4)) for number in reversed(range(len(nodes))) if not claims[number]]
    while waiting:
        number, bone, world = waiting.pop()
        node = nodes[number]
        world = world @ rest_matrix(node)
        if number in joints and node.get("name") and uses[node["name"]] == 1:
            parents[node["name"]] = bone
            bone = node["name"]
            places[bone] = world[:3, 3]
        below = [child for child in node.get("children", []) if child in range(len(nodes)) and claims[child] == 1]
        waiting += [(child, bone, world) for child in reversed(below)]
    return parents, places


def rest_matrix(node: dict[str, Any]) -> np.ndarray:
    """A node's place, turn and size in the rest pose, against the node it hangs under."""
    x, y, z, w = np.array(node.get("rotation", [0, 0, 0, 1]), dtype=np.float64)
    turn = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    matrix = np.eye(4)
    matrix[:3, :3] = turn * np.array(node.get("scale", [1, 1, 1]), dtype=np.float64)
    matrix[:3, 3] = node.get("translation", [0, 0, 0])
    return matrix


def shows_its_hinge(leg: dict[str, Any], places: dict[str, np.ndarray]) -> bool:
    """Whether a leg's rest pose bends its knee clearly enough, and toward its toes, to show which way the knee hinges."""
    hip, knee, ankle, toe = (places[leg[part]] for part in (*LEG, "toe"))
    line = direction(ankle - hip)
    # The knee stands out from the line between hip and ankle to this side, and the toes point to that one.
    out = direction(knee - hip) - direction(ankle - knee)
    ahead = direction(toe - ankle - line * (line @ (toe - ankle)))
    bend = np.degrees(2 * np.arcsin(min(np.linalg.norm(out) / 2, 1)))
    return bool(bend >= LEAST_KNEE_BEND and direction(out) @ ahead >= np.cos(np.radians(MOST_KNEE_ASIDE)))


def direction(way: np.ndarray) -> np.ndarray:
    """A way from one place to another with a length of one, or of nothing when the two are the same place."""
    length = np.linalg.norm(way)
    return way / length if length > 0 else way


def limbs_in(parents: dict[str, str | None]) -> dict[str, Any]:
    """The limbs that bones, as `read_bones` gives them, are named and ordered as, whether or not they have skin."""
    named = name_parts(parents)
    found: dict[str, Any] = {"arms": [], "legs": [], "parts": [], "counts": {"arms": 0, "legs": 0}}
    for side in SIDE_NAMES:
        arm = chain_of([pick(named, side, part) for part in ARM], parents)
        if arm:
            found["counts"]["arms"] += 1
            found["parts"] += limb_parts(arm, f"{SIDE_NAMES[side]} arm", f"{SIDE_NAMES[side]} hand", parents)
            fingers = fingers_of(named, side, arm[-1], parents)
            thumb = fingers.pop(THUMB, [])
            if len(fingers) >= LEAST_FINGERS:
                found["arms"].append({"side": side, **dict(zip(ARM, arm)), "fingers": fingers, "thumb": thumb})
    for side in SIDE_NAMES:
        leg = chain_of([pick(named, side, part) for part in LEG], parents)
        if leg:
            found["counts"]["legs"] += 1
            found["parts"] += limb_parts(leg, f"{SIDE_NAMES[side]} leg", f"{SIDE_NAMES[side]} foot", parents)
            toe = pick(named, side, "toe")
            if toe and is_under(toe, leg[-1], parents):
                found["legs"].append({**dict(zip(LEG, leg)), "toe": toe, "sole": with_all_under(leg[-1], parents)})
    return found


def name_parts(names: dict[str, str | None]) -> dict[tuple[str, str], list[str]]:
    """The bones whose names say what they are, by side and part. A finger's part is its name and joint: "index 1"."""
    named: dict[tuple[str, str], list[str]] = {}
    for name in names:
        words = [word.lower() for word in WORDS.findall(name.rpartition(":")[2])]
        sides = [word for word in words if word in SIDES]
        if len(sides) != 1:
            continue
        words.remove(sides[0])
        if words and words[0] in PREFIXES:
            words = words[1:]
        part = finger_joint(words) or "".join(words)
        named.setdefault((SIDES[sides[0]], part), []).append(name)
    return named


def finger_joint(words: list[str]) -> str | None:
    """Which joint of which finger a bone's words name, as "index 1", or None when it is no finger's."""
    if len(words) == 3 and words[0] in FINGER_PREFIXES:
        words = words[1:]
    if len(words) != 2 or words[0] not in (*FINGERS, THUMB):
        return None
    joint = int(words[1]) if words[1].isdigit() else JOINTS.get(words[1])
    return f"{words[0]} {joint}" if joint in FINGER_BONES else None


def pick(named: dict[tuple[str, str], list[str]], side: str, part: str) -> str | None:
    """The one bone that is this part of an arm or a leg, or None when there is none or the names leave a choice."""
    for spellings in (PARTS, SHORT_PARTS):
        found = [name for word, meant in spellings.items() if meant == part for name in named.get((side, word), [])]
        if found:
            return the_one(found)
    return None


def the_one(names: list[str]) -> str | None:
    """The only name of a list, or the only one marked as moving the skin; None when there is none or a choice."""
    marked = [name for name in names if WORDS.findall(name)[0].lower() == DEFORM]
    chosen = marked or names
    return chosen[0] if len(chosen) == 1 else None


def chain_of(bones: list[str | None], parents: dict[str, str | None]) -> list[str] | None:
    """These bones, when each is there and hangs under the one before it."""
    chain = [bone for bone in bones if bone is not None]
    if len(chain) < len(bones) or not all(is_under(low, high, parents) for high, low in zip(chain, chain[1:])):
        return None
    return chain


def fingers_of(
    named: dict[tuple[str, str], list[str]],
    side: str,
    hand: str,
    parents: dict[str, str | None],
) -> dict[str, list[str]]:
    """The fingers of a hand that have all three bones, the thumb's side first, and the thumb under its own name."""
    found = {}
    for finger in (*FINGERS, THUMB):
        chain = chain_of([the_one(named.get((side, f"{finger} {joint}"), [])) for joint in FINGER_BONES], parents)
        if chain and is_under(chain[0], hand, parents):
            found[finger] = chain
    return found


def is_under(bone: str, top: str, parents: dict[str, str | None]) -> bool:
    """Whether a bone hangs under another, at any depth."""
    parent = parents[bone]
    while parent is not None and parent != top:
        parent = parents[parent]
    return parent is not None


def limb_parts(chain: list[str], limb: str, end: str, parents: dict[str, str | None]) -> list[dict[str, Any]]:
    """Every bone of a limb, helpers included, in two parts: down to its hand or foot, and from there on."""
    whole, beyond = with_all_under(chain[0], parents), with_all_under(chain[-1], parents)
    return [{"title": limb, "bones": [bone for bone in whole if bone not in beyond]}, {"title": end, "bones": beyond}]


def with_all_under(top: str, parents: dict[str, str | None]) -> list[str]:
    """A bone and every bone under it."""
    return [bone for bone in parents if bone == top or is_under(bone, top, parents)]
