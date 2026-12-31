"""Turn bone world matrices into anatomical joint angles, with every neutral pose derived from the bind pose.

A bone's long axis is its local +Y (the glTF export of a Blender bone). Angles are split in the order
Y (twist or roll), Z (spread or tilt), X (curl or nod), which stays valid past 90 degrees of curl.
"""
import numpy as np


def unit(v):
    """Normalise vectors along the last axis."""
    return v / np.maximum(np.linalg.norm(v, axis=-1), 1e-12)[..., None]


def across(v, axis):
    """The part of v at right angles to a unit axis."""
    return unit(v - axis * (v * axis).sum(axis=-1)[..., None])


def frame(long_axis, sideways):
    """Basis with columns X = sideways (made square to long), Y = long, Z = X x Y."""
    y = unit(long_axis)
    x = across(sideways, y)
    return np.stack([x, y, np.cross(x, y)], axis=-1)


def split(m):
    """Roll about Y, turn about Z and bend about X of rotation matrices (samples, 3, 3), in degrees."""
    roll = np.arctan2(-m[:, 2, 0], m[:, 0, 0])
    z = np.arctan2(m[:, 1, 0], np.hypot(m[:, 0, 0], m[:, 2, 0]))
    x = np.arctan2(-m[:, 1, 2], m[:, 1, 1])
    return np.degrees(roll), np.degrees(z), np.degrees(x)


def turns(matrices):
    """World rotation without scale of world matrices (..., 4, 4)."""
    m = matrices[..., :3, :3]
    return m / np.linalg.norm(m, axis=-2)[..., None, :]


class Skeleton:
    """Bind pose positions and rotations, looked up by bone name."""

    def __init__(self, glb):
        """Keep the file's default pose as the neutral reference."""
        self.glb = glb
        self.rest = glb.rest_world()

    def point(self, name, world=None):
        """Bone origin in the bind pose, or at every sample of a world array."""
        i = self.glb.index[name]
        return self.rest[i, :3, 3] if world is None else world[:, i, :3, 3]

    def turn(self, name, world=None):
        """Bone world rotation in the bind pose, or at every sample."""
        i = self.glb.index[name]
        return turns(self.rest[i]) if world is None else turns(world[:, i])


class Arm:
    """Elbow, forearm, wrist, fingers and thumb of one side, described by the config's arm entry."""

    def __init__(self, skeleton, bones):
        """Derive the elbow hinge, the handshake neutral and each digit's neutral from the bind pose."""
        self.sk, self.bones = skeleton, bones
        self.side = 1.0 if bones["side"] == "L" else -1.0
        shoulder, elbow, wrist = (skeleton.point(bones[k]) for k in ("upper", "fore", "hand"))
        self.upper_rest, self.fore_rest = unit(elbow - shoulder), unit(wrist - elbow)
        self.hinge = skeleton.turn(bones["upper"]).T @ unit(np.cross(self.upper_rest, self.fore_rest))
        fingers = bones["fingers"]
        names = list(fingers)
        thumb_side = skeleton.point(fingers[names[0]][0]) - skeleton.point(fingers[names[-1]][0])
        hand = frame(skeleton.turn(bones["hand"])[:, 1], -self.side * thumb_side)
        self.hand_frame = skeleton.turn(bones["hand"]).T @ hand
        self.fingers = [self._finger(chain, hand) for chain in fingers.values()]
        self.thumb = self._thumb(bones["thumb"], hand) if bones.get("thumb") else []

    def _finger(self, chain, hand):
        """Neutral of each hinge: the segment before it, the hand's long axis for the knuckle."""
        sk, parents = self.sk, [self.bones["hand"]] + chain[:-1]
        joints, before = [], hand
        for parent, name in zip(parents, chain):
            bent = frame(sk.turn(name)[:, 1], hand[:, 0])
            joints.append((parent, name, sk.turn(parent).T @ before, sk.turn(name).T @ bent))
            before = bent
        return joints

    def _thumb(self, chain, hand):
        """Every thumb joint is measured from its own rest pose about the config's hinge axes."""
        sk, parents = self.sk, [self.bones["hand"]] + chain[:-1]
        mirror = np.array([1.0, self.side, self.side])
        base_axis = hand[:, 0]
        if "thumb_hinge_axis" in self.bones:
            hinge_axis = hand @ (np.array(self.bones["thumb_hinge_axis"]) * mirror)
        else:
            first, second = sk.turn(chain[0])[:, 1], sk.turn(chain[1])[:, 1]
            hinge_axis = unit(np.cross(first, second))
            hinge_axis = hinge_axis if hinge_axis @ base_axis > 0 else -hinge_axis
        joints = []
        for i, (parent, name) in enumerate(zip(parents, chain)):
            rest = frame(sk.turn(name)[:, 1], base_axis if i == 0 else hinge_axis)
            joints.append((parent, name, sk.turn(parent).T @ rest, sk.turn(name).T @ rest))
        return joints

    def _joint(self, world, parent, name, fixed, moving):
        """Curl, spread and twist of one digit joint at every sample."""
        a = self.sk.turn(parent, world) @ fixed
        b = self.sk.turn(name, world) @ moving
        twist, z, curl = split(np.swapaxes(a, 1, 2) @ b)
        return curl, -self.side * z, self.side * twist

    def measure(self, world):
        """Every angle of this arm at every sample, as {(measure, bone): values}."""
        sk, b = self.sk, self.bones
        shoulder, elbow, wrist = (sk.point(b[k], world) for k in ("upper", "fore", "hand"))
        upper, fore = unit(elbow - shoulder), unit(wrist - elbow)
        hinge = unit(sk.turn(b["upper"], world) @ self.hinge)
        out = {}
        bend = np.arctan2((np.cross(upper, fore) * hinge).sum(axis=1), (upper * fore).sum(axis=1))
        out[("elbow_bend", b["fore"])] = np.degrees(bend)
        out[("elbow_sideways", b["fore"])] = np.degrees(np.arcsin(np.clip((fore * hinge).sum(axis=1), -1, 1)))
        handshake = frame(fore, self.side * across(upper, fore))
        hand = sk.turn(b["hand"], world) @ self.hand_frame
        roll, z, nod = split(np.swapaxes(handshake, 1, 2) @ hand)
        tilt = self.side * z
        out[("forearm_roll", b["hand"])] = roll
        out[("wrist_nod", b["hand"])], out[("wrist_tilt", b["hand"])] = nod, tilt
        scale_nod = np.where(nod > 0, 80.0, 70.0)
        scale_tilt = np.where(tilt > 0, 20.0, 35.0)
        out[("wrist_ellipse", b["hand"])] = np.hypot(nod / scale_nod, tilt / scale_tilt)
        if b.get("twist_bone") in sk.glb.index:
            rest = frame(self.fore_rest, self.side * across(self.upper_rest, self.fore_rest))
            carried = sk.turn(b["twist_bone"], world) @ (sk.turn(b["twist_bone"]).T @ rest)
            out[("wrist_twist", b["hand"])] = split(np.swapaxes(carried, 1, 2) @ hand)[0]
        for chain in self.fingers:
            for joint in chain:
                curl, spread, twist = self._joint(world, *joint)
                name = joint[1]
                out[("curl", name)], out[("spread", name)], out[("twist", name)] = curl, spread, twist
        for joint in self.thumb:
            curl, spread, twist = self._joint(world, *joint)
            name = joint[1]
            out[("thumb_curl", name)], out[("thumb_spread", name)], out[("thumb_twist", name)] = curl, spread, twist
        self._coupled(out)
        if b.get("chest") in sk.glb.index:
            chest = sk.turn(b["chest"], world) @ sk.turn(b["chest"]).T
            offset = elbow - sk.point(b["chest"], world)
            out[("elbow_own_side_mm", b["fore"])] = self.side * np.einsum("tij,ti->tj", chest, offset)[:, 0] * 1000
        return out

    def _coupled(self, out):
        """The rules that tie joints together: spread fading with curl, tip following middle, neighbours."""
        for chain in self.fingers:
            base, middle, tip = (joint[1] for joint in chain)
            allowed = 15 * (1 - 0.85 * np.clip(out[("curl", base)] / 90, 0, 1))
            out[("spread_of_allowed", base)] = np.abs(out[("spread", base)]) / allowed
            bent = np.abs(out[("curl", middle)]) > 5
            expected = np.where(bent, out[("curl", tip)] / np.where(bent, out[("curl", middle)], 1), 0.67)
            out[("tip_over_middle", tip)] = expected
        for i, first in enumerate(self.fingers):
            for j in range(i + 1, len(self.fingers)):
                second = self.fingers[j]
                key = "neighbour_index" if i == 0 else "neighbour_other"
                gap = np.abs(out[("curl", first[0][1])] - out[("curl", second[0][1])])
                out[(key, "%s~%s" % (first[0][1], second[0][1]))] = gap
