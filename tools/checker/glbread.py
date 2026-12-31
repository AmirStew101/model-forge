"""Read a character GLB: node tree, animations, skin, sampling and forward kinematics (numpy only)."""
import json
import struct
from pathlib import Path

import numpy as np

SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
TYPES = {5126: np.float32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8, 5125: np.uint32}


class Glb:
    """One GLB file: its nodes, rest pose, animations and skinned meshes."""

    def __init__(self, path):
        """Parse the JSON and binary chunks and keep the node tree in parent-first order."""
        with open(path, "rb") as handle:
            data = handle.read()
        if data[:4] != b"glTF":
            raise ValueError("%s is not a GLB file" % path)
        length = struct.unpack_from("<I", data, 8)[0]
        offset, self.doc, self.blob = 12, None, None
        while offset < length:
            size, kind = struct.unpack_from("<II", data, offset)
            chunk = data[offset + 8:offset + 8 + size]
            if kind == 0x4E4F534A:
                self.doc = json.loads(chunk)
            elif kind == 0x004E4942:
                self.blob = chunk
            offset += 8 + size
        nodes = self.doc["nodes"]
        self.names = [node.get("name", str(i)) for i, node in enumerate(nodes)]
        self.index = {name: i for i, name in enumerate(self.names)}
        self.parent = [-1] * len(nodes)
        for i, node in enumerate(nodes):
            for child in node.get("children", []):
                self.parent[child] = i
        self.order = self._parent_first()
        self.rest_t = np.array([node.get("translation", [0, 0, 0]) for node in nodes], float)
        self.rest_r = np.array([node.get("rotation", [0, 0, 0, 1]) for node in nodes], float)
        self.rest_s = np.array([node.get("scale", [1, 1, 1]) for node in nodes], float)
        self.unit = 1.0
        self.unit = self._world_unit()
        self.animations = self._read_animations(Path(path).stem)

    def _world_unit(self):
        """World units per metre: an export through FBX can leave the whole rig scaled by 100."""
        joints = [joint for skin in self.doc.get("skins", []) for joint in skin["joints"]]
        if not joints:
            return 1.0
        lengths = np.linalg.norm(self.rest_world()[joints, :3, :3], axis=1)
        unit = float(np.median(lengths))
        return 1.0 if abs(unit - 1) < 1e-3 else unit

    def _parent_first(self):
        """Return node indices so that every parent comes before its children."""
        order, stack = [], [i for i, parent in enumerate(self.parent) if parent < 0]
        while stack:
            i = stack.pop()
            order.append(i)
            stack.extend(self.doc["nodes"][i].get("children", []))
        return order

    def accessor(self, index):
        """Return an accessor as a float array of shape (count, width)."""
        acc = self.doc["accessors"][index]
        view = self.doc["bufferViews"][acc["bufferView"]]
        width = SIZES[acc["type"]]
        dtype = np.dtype(TYPES[acc["componentType"]])
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        stride = view.get("byteStride", 0) or dtype.itemsize * width
        if stride == dtype.itemsize * width:
            raw = np.frombuffer(self.blob, dtype=dtype, count=acc["count"] * width, offset=start)
            raw = raw.reshape(acc["count"], width)
        else:
            span = stride * (acc["count"] - 1) + dtype.itemsize * width
            packed = np.frombuffer(self.blob, dtype=np.uint8, count=span, offset=start)
            rows = np.arange(acc["count"])[:, None] * stride + np.arange(dtype.itemsize * width)
            raw = packed[rows].view(dtype).reshape(acc["count"], width)
        out = raw.astype(np.float64)
        if acc.get("normalized"):
            out /= float(np.iinfo(TYPES[acc["componentType"]]).max)
        return out

    def _read_animations(self, stem):
        """Return {clip: {(node, path): (times, values, interpolation)}} for every animation."""
        clips = {}
        listed = self.doc.get("animations", [])
        for number, anim in enumerate(listed):
            tracks = {}
            for channel in anim["channels"]:
                sampler = anim["samplers"][channel["sampler"]]
                target = channel["target"]
                interpolation = sampler.get("interpolation", "LINEAR")
                if interpolation == "CUBICSPLINE":
                    raise ValueError("CUBICSPLINE animation is not supported: export with linear keys")
                times = self.accessor(sampler["input"])[:, 0]
                values = self.accessor(sampler["output"])
                tracks[(target["node"], target["path"])] = (times, values, interpolation)
            name = anim.get("name") or (stem if len(listed) == 1 else "%s_%d" % (stem, number))
            clips[name] = tracks
        return clips

    def local_pose(self, tracks, times):
        """Sample local translation, rotation and scale of every node at the given times."""
        count = len(times)
        t = np.repeat(self.rest_t[None], count, axis=0)
        r = np.repeat(self.rest_r[None], count, axis=0)
        s = np.repeat(self.rest_s[None], count, axis=0)
        stores = {"translation": t, "rotation": r, "scale": s}
        for (node, path), (keys, values, interpolation) in tracks.items():
            if path not in stores:
                continue
            stores[path][:, node] = sample_track(keys, values, interpolation, times, path == "rotation")
        return t, r, s

    def world_matrices(self, t, r, s):
        """Forward kinematics in metres: world matrix of every node at every sample, (samples, nodes, 4, 4)."""
        local = np.zeros(t.shape[:2] + (4, 4))
        local[..., :3, :3] = quat_to_matrix(r) * s[..., None, :]
        local[..., :3, 3] = t
        local[..., 3, 3] = 1.0
        world = np.empty_like(local)
        for i in self.order:
            parent = self.parent[i]
            world[:, i] = local[:, i] if parent < 0 else world[:, parent] @ local[:, i]
        world[:, :, :3] /= self.unit
        return world

    def rest_world(self):
        """World matrix of every node in the file's default pose."""
        return self.world_matrices(self.rest_t[None], self.rest_r[None], self.rest_s[None])[0]

    def skinned(self):
        """Every skinned vertex: its mesh, joints (node indices), weights, joint-space offsets and triangles."""
        meshes = []
        for node in self.doc["nodes"]:
            if "mesh" not in node or "skin" not in node:
                continue
            skin = self.doc["skins"][node["skin"]]
            inverse = self.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
            node_of = np.array(skin["joints"])
            joints, weights, offsets, triangles, count = [], [], [], [], 0
            for primitive in self.doc["meshes"][node["mesh"]]["primitives"]:
                attributes = primitive["attributes"]
                if "JOINTS_0" not in attributes:
                    continue
                positions = self.accessor(attributes["POSITION"])
                local = self.accessor(attributes["JOINTS_0"]).astype(int)
                weight = self.accessor(attributes["WEIGHTS_0"])
                weight = weight / np.maximum(weight.sum(axis=1), 1e-9)[:, None]
                points = np.concatenate([positions, np.ones((len(positions), 1))], axis=1)
                joints.append(node_of[local])
                weights.append(weight)
                offsets.append(np.einsum("vkij,vj->vki", inverse[local], points))
                corners = (self.accessor(primitive["indices"])[:, 0].astype(int) if "indices" in primitive
                           else np.arange(len(positions)))
                triangles.append(corners.reshape(-1, 3) + count)
                count += len(positions)
            if count:
                meshes.append({"name": node.get("name", ""), "joints": np.concatenate(joints),
                               "weights": np.concatenate(weights), "offsets": np.concatenate(offsets),
                               "triangles": np.concatenate(triangles)})
        return meshes


class Surface:
    """A set of skinned vertices that can be posed, or searched for its lowest point without posing all of it."""

    def __init__(self, joints, weights, offsets, rest_world, cell=0.1):
        """Group vertices that sit close together on one bone, and bound each group on each bone it follows."""
        self.main = joints[np.arange(len(joints)), weights.argmax(axis=1)]
        rest = skin_positions(rest_world[None], joints, weights, offsets)[0]
        height = rest[:, 1]
        keys = np.concatenate([np.floor(rest / cell).astype(int), self.main[:, None]], axis=1)
        _, group = np.unique(keys, axis=0, return_inverse=True)
        order = np.argsort(group.ravel(), kind="stable")
        self.joints, self.weights, self.offsets = joints[order], weights[order], offsets[order]
        self.main, group, height = self.main[order], group.ravel()[order], height[order]
        self.starts = np.flatnonzero(np.diff(group, prepend=-1))
        self.sizes = np.diff(np.append(self.starts, len(group)))
        self.lowest_first = np.array([a + int(height[a:a + n].argmin()) for a, n in zip(self.starts, self.sizes)])
        used = self.weights > 0
        owner = np.repeat(group, used.sum(axis=1))
        bone = self.joints[used]
        offset = self.offsets[used][:, :3]
        pairs, which = np.unique(np.stack([owner, bone], axis=1), axis=0, return_inverse=True)
        by_pair = np.argsort(which.ravel(), kind="stable")
        firsts = np.flatnonzero(np.diff(which.ravel()[by_pair], prepend=-1))
        low = np.minimum.reduceat(offset[by_pair], firsts, axis=0)
        high = np.maximum.reduceat(offset[by_pair], firsts, axis=0)
        self.pair_bone = pairs[:, 1]
        self.pair_first = np.flatnonzero(np.diff(pairs[:, 0], prepend=-1))
        self.centre, self.half = (low + high) / 2, (high - low) / 2

    def __len__(self):
        """Number of vertices."""
        return len(self.main)

    def heights(self, world, index):
        """World height of the chosen vertices at every sample, shape (samples, vertices)."""
        rows = world[:, :, 1, :]
        return np.einsum("tvkj,vkj,vk->tv", rows[:, self.joints[index]], self.offsets[index], self.weights[index],
                         optimize=True)

    def lowest(self, world, chunk=12):
        """Height and bone of the lowest vertex at every sample, exact over all vertices."""
        low = np.empty(len(world))
        bone = np.empty(len(world), int)
        for start in range(0, len(world), chunk):
            block = world[start:start + chunk]
            rows = block[:, :, 1, :][:, self.pair_bone]
            floor = ((rows[..., :3] * self.centre).sum(axis=-1) + rows[..., 3]
                     - (np.abs(rows[..., :3]) * self.half).sum(axis=-1))
            floor = np.minimum.reduceat(floor, self.pair_first, axis=1)
            known = self.heights(block, self.lowest_first).min(axis=1)
            wanted = np.flatnonzero((floor <= known[:, None] + 1e-9).any(axis=0))
            index = np.concatenate([np.arange(self.starts[c], self.starts[c] + self.sizes[c]) for c in wanted])
            found = self.heights(block, index)
            best = found.argmin(axis=1)
            low[start:start + chunk] = found[np.arange(len(block)), best]
            bone[start:start + chunk] = self.main[index[best]]
        return low, bone


def skin_positions(world, joints, weights, offsets):
    """World positions of skinned vertices at every sample, shape (samples, vertices, 3), in world's precision."""
    out = np.zeros((len(world), len(joints), 3), world.dtype)
    offsets, weights = offsets.astype(world.dtype), weights.astype(world.dtype)
    for k in range(joints.shape[1]):
        used = np.flatnonzero(weights[:, k] > 0)
        order = used[np.argsort(joints[used, k], kind="stable")]
        starts = np.flatnonzero(np.diff(joints[order, k], prepend=-1))
        for first, last in zip(starts, np.append(starts[1:], len(order))):
            mine = order[first:last]
            matrix = np.swapaxes(world[:, joints[mine[0], k], :3, :], 1, 2)
            out[:, mine] += np.matmul(offsets[mine, k] * weights[mine, k, None], matrix)
    return out


def sample_track(keys, values, interpolation, times, is_rotation):
    """Evaluate one keyed track at many times, by slerp for rotations and lerp otherwise."""
    if len(keys) == 1 or (values == values[0]).all():
        return values[:1]
    low = np.minimum(np.maximum(np.searchsorted(keys, times + 1e-7, side="right") - 1, 0), len(keys) - 2)
    span = keys[low + 1] - keys[low]
    alpha = np.minimum(np.maximum((times - keys[low]) / np.where(span > 0, span, 1), 0), 1)
    if interpolation == "STEP":
        return values[low + (alpha >= 1)]
    a, b = values[low], values[low + 1]
    if not is_rotation:
        return a + (b - a) * alpha[:, None]
    return slerp(a, b, alpha)


def slerp(a, b, alpha):
    """Shortest-arc quaternion interpolation of two arrays of shape (count, 4)."""
    cosine = (a * b).sum(axis=1)
    b = np.where(cosine[:, None] < 0, -b, b)
    cosine = np.minimum(np.abs(cosine), 1.0)
    arc = np.arccos(cosine)
    sine = np.sin(arc)
    flat = sine < 1e-6
    safe = np.where(flat, 1.0, sine)
    x = np.where(flat, 1 - alpha, np.sin((1 - alpha) * arc) / safe)
    y = np.where(flat, alpha, np.sin(alpha * arc) / safe)
    out = a * x[:, None] + b * y[:, None]
    return out / np.linalg.norm(out, axis=1)[:, None]


def quat_to_matrix(q):
    """Rotation matrices (..., 3, 3) of quaternions (..., 4) in x, y, z, w order."""
    q = q / np.linalg.norm(q, axis=-1)[..., None]
    x, y, z, w = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    out = np.empty(q.shape[:-1] + (3, 3))
    out[..., 0, 0] = 1 - 2 * (y * y + z * z)
    out[..., 0, 1] = 2 * (x * y - z * w)
    out[..., 0, 2] = 2 * (x * z + y * w)
    out[..., 1, 0] = 2 * (x * y + z * w)
    out[..., 1, 1] = 1 - 2 * (x * x + z * z)
    out[..., 1, 2] = 2 * (y * z - x * w)
    out[..., 2, 0] = 2 * (x * z - y * w)
    out[..., 2, 1] = 2 * (y * z + x * w)
    out[..., 2, 2] = 1 - 2 * (x * x + y * y)
    return out


def quat_angle(a, b):
    """Degrees between two arrays of quaternions; a quaternion and its negative are the same turn."""
    a = a / np.linalg.norm(a, axis=-1)[..., None]
    b = b / np.linalg.norm(b, axis=-1)[..., None]
    cosine = np.minimum(np.abs((a * b).sum(axis=-1)), 1.0)
    return np.degrees(2 * np.arccos(cosine))
