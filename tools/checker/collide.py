"""Limbs and guns passing into other parts of the body, measured on the posed mesh.

The body mesh is thinned once (one vertex per small cell per bone) and posed at every sample. For each
moving part and each other part, the moving part's skin points are tested for being inside the other
part's own skin (ray winding, two of three axes), so a part's own folds and the holes left by removing a
part cannot count. Depth is the distance from an inside point to the other part's nearest skin.
"""
import numpy as np

import glbread


class Body:
    """A character's thinned collision mesh, split into named parts, and the points that move."""

    def __init__(self, character, meshes):
        """Join the body meshes, name every vertex's part and thin the mesh for testing."""
        self.character, self.rules = character, character.config["collision"]
        rest = character.glb.rest_world()
        body = [mesh for mesh in meshes if mesh["name"] in self.rules["body_meshes"]]
        if not body:
            raise ValueError("no body mesh named %s in %s" % (self.rules["body_meshes"], character.path))
        joints, weights, offsets, triangles, count = [], [], [], [], 0
        for mesh in body:
            joints.append(mesh["joints"])
            weights.append(mesh["weights"])
            offsets.append(mesh["offsets"])
            triangles.append(mesh["triangles"] + count)
            count += len(mesh["joints"])
        joints, weights, offsets = (np.concatenate(a) for a in (joints, weights, offsets))
        triangles = np.concatenate(triangles)
        points = glbread.skin_positions(rest[None], joints, weights, offsets)[0]
        main = joints[np.arange(len(joints)), weights.argmax(axis=1)]
        part = np.array(self._parts(), dtype=object)[main]

        keys = np.concatenate([np.floor(points / self.rules["mesh_cell_m"]).astype(int), main[:, None]], axis=1)
        _, first, group = np.unique(keys, axis=0, return_index=True, return_inverse=True)
        thin = group.ravel()[triangles]
        distinct = (thin[:, 0] != thin[:, 1]) & (thin[:, 1] != thin[:, 2]) & (thin[:, 0] != thin[:, 2])
        self.triangles = thin[distinct]
        self.joints, self.weights, self.offsets = joints[first], weights[first], offsets[first]
        self.part = part[first]

        self.points = {}
        spacing = self.rules["point_spacing_m"]
        for name in self.rules["movers"]:
            mine = np.flatnonzero(part == name)
            if len(mine):
                cells = np.floor(points[mine] / spacing).astype(int)
                mine = mine[np.unique(cells, axis=0, return_index=True)[1]]
                self.points[name] = (joints[mine], weights[mine], offsets[mine])
        self.solids = {}

    def _parts(self):
        """For every node, the named part it belongs to: its own entry, else its parent's."""
        glb = self.character.glb
        part = [None] * len(glb.names)
        roots = {bone: name for name, bones in self.rules["parts"].items() for bone in bones}
        for i in glb.order:
            parent = glb.parent[i]
            part[i] = roots.get(glb.names[i], part[parent] if parent >= 0 else None)
        return part

    def nodes_of(self, name):
        """The nodes that belong to a part."""
        return [i for i, part in enumerate(self._parts()) if part == name]

    def solid(self, name):
        """A part as a closed volume: its own skin with every opening capped by a fan to the opening's middle.

        Returns the body vertices used, the triangles over them (a cap's middle numbered after the
        vertices) and, for each cap, the vertices whose mean is its middle.
        """
        if name not in self.solids:
            own = self.triangles[self.part[self.triangles[:, 0]] == name]
            used, local = np.unique(own, return_inverse=True)
            local = local.reshape(-1, 3)
            edges = np.concatenate([local[:, [0, 1]], local[:, [1, 2]], local[:, [2, 0]]])
            ends, which = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True)
            net = np.bincount(which.ravel(), weights=np.where(edges[:, 0] < edges[:, 1], 1, -1), minlength=len(ends))
            open_edges = []
            for (a, b), count in zip(ends[net != 0].tolist(), net[net != 0].astype(int).tolist()):
                open_edges += [(a, b) if count > 0 else (b, a)] * abs(count)
            loops, caps = [], []
            for number, group in enumerate(connected(open_edges)):
                loops.append(np.unique(np.array(group)))
                caps += [(b, a, len(used) + number) for a, b in group]
            triangles = np.concatenate([local, np.array(caps, int).reshape(-1, 3)])
            self.solids[name] = (used, triangles, loops)
        return self.solids[name]


def connected(edges):
    """Group edges that share vertices."""
    parent = {}

    def root(i):
        """The representative of a vertex's group, shortening the chain on the way."""
        while parent.setdefault(i, i) != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in edges:
        parent[root(a)] = root(b)
    groups = {}
    for a, b in edges:
        groups.setdefault(root(a), []).append((a, b))
    return list(groups.values())


def ignored(rules, first, second):
    """Parts that are joined or always touch are not tested against each other."""
    if first == second:
        return True
    return [first, second] in rules["ignore"] or [second, first] in rules["ignore"]


def penetrations(body, world, guns):
    """{(mover, part): depth at every sample} for limbs and guns inside other parts.

    world is the posed skeleton at the samples; guns are (name, holding parts, points, shown) with points
    shaped (samples, points, 3) and shown a per-sample mask. A pair whose parts have not moved against
    each other since it was measured is not measured again.
    """
    rules, samples, index = body.rules, len(world), body.character.glb.index
    # Single precision is far finer than the mesh and halves the work.
    world = world.astype(np.float32)
    skin = glbread.skin_positions(world, body.joints, body.weights, body.offsets)
    movers = [(name, (name,), glbread.skin_positions(world, *data), np.ones(samples, bool))
              for name, data in body.points.items()]
    movers += [(name, holding, places, shown) for name, holding, places, shown in guns]
    posed = {}
    for part in rules["parts"]:
        used, triangles, loops = body.solid(part)
        if len(used) == 0:
            continue
        vertices = skin[:, used]
        middles = [vertices[:, loop].mean(axis=1) for loop in loops]
        vertices = np.concatenate([vertices] + [middle[:, None] for middle in middles], axis=1)
        a, b, c = (vertices[:, triangles[:, i]] for i in range(3))
        bounds = (np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c))
        posed[part] = (vertices, triangles, len(used), vertices.min(axis=1), vertices.max(axis=1), bounds)

    found = {}
    for mover, excluded, places, shown in movers:
        low, high = places.min(axis=1), places.max(axis=1)
        for part, (vertices, triangles, count, bottom, top, bounds) in posed.items():
            if ignored(rules, mover, part) or part in excluded:
                continue
            near = np.flatnonzero(shown & (low <= top).all(axis=1) & (high >= bottom).all(axis=1))
            if len(near) == 0:
                continue
            first, stands_for = distinct(places[near], world[near, index[rules["parts"][part][0]]], rules["same_pose_m"])
            every, near = near, near[first]
            inside = (places[near] >= bottom[near, None]) & (places[near] <= top[near, None])
            row, column = np.nonzero(inside.all(axis=2))
            if len(row) == 0:
                continue
            row, column = near[row], column
            points = places[row, column]
            hit = within(points, row, vertices, triangles, bounds)
            if not hit.any():
                continue
            depth = distance_to(points[hit], row[hit], vertices, triangles, count)
            series = np.zeros(samples)
            np.maximum.at(series, row[hit], depth)
            series[every] = series[near][stands_for]
            found[(mover, part)] = series
    return found


def distinct(places, bone, same):
    """Which samples differ in where the moving points are as seen from the other part's bone.

    Returns the samples to measure and, for every sample, the position in that list that stands for it.
    """
    probe = places[:, ::max(places.shape[1] // 24, 1)] - bone[:, None, :3, 3]
    seen = np.matmul(probe, bone[:, :3, :3]).reshape(len(places), -1)
    keys = np.round(seen / same).astype(np.int64)
    _, first, group = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    return first, group.ravel()


def within(points, sample, vertices, triangles, bounds):
    """Whether each point is inside the volume posed at its own sample, by two of three ray directions."""
    # The samples arrive in order.
    starts = np.diff(sample, prepend=-1) != 0
    used, which = sample[starts], np.cumsum(starts) - 1
    low, high = np.full((len(used), 3), np.inf), np.full((len(used), 3), -np.inf)
    np.minimum.at(low, which, points)
    np.maximum.at(high, which, points)
    smallest, largest = bounds
    votes = np.zeros(len(points), int)
    for axis in range(3):
        # The third ray only settles points the first two disagree about.
        asked = np.flatnonzero(votes == 1) if axis == 2 else np.arange(len(points))
        if len(asked) == 0:
            break
        u, v = (axis + 1) % 3, (axis + 2) % 3
        rows, columns = [], []
        for start in range(0, len(used), 256):
            chunk = used[start:start + 256]
            near = ((smallest[chunk, :, u] <= high[start:start + 256, None, u])
                    & (largest[chunk, :, u] >= low[start:start + 256, None, u])
                    & (smallest[chunk, :, v] <= high[start:start + 256, None, v])
                    & (largest[chunk, :, v] >= low[start:start + 256, None, v])
                    & (largest[chunk, :, axis] >= low[start:start + 256, None, axis]))
            row, column = np.nonzero(near)
            rows.append(row + start)
            columns.append(column)
        rows, columns = np.concatenate(rows), np.concatenate(columns)
        if len(rows) == 0:
            continue
        # Lay the samples side by side so that one call handles them all without their mixing.
        corners = vertices[used[rows][:, None], triangles[columns]]
        apart = corners[:, :, u].max() - corners[:, :, u].min() + 0.1
        corners[:, :, u] += rows[:, None] * apart
        shifted = points[asked]
        shifted[:, u] += which[asked] * apart
        votes[asked] += crossings(shifted, corners, axis)
    return votes >= 2


def distance_to(points, sample, vertices, triangles, count):
    """Distance from each point to the part's skin (not its caps) posed at the point's own sample."""
    skin_only = triangles[(triangles < count).all(axis=1)]
    out = np.empty(len(points))
    for value in np.unique(sample):
        mine = np.flatnonzero(sample == value)
        corners = vertices[value][skin_only]
        # Corners, edge middles and centres sample the skin finely enough to measure to.
        others = np.concatenate([vertices[value][:count], corners.mean(axis=1),
                                 (corners + np.roll(corners, 1, axis=1)).reshape(-1, 3) / 2])
        close = ((others > points[mine].min(axis=0) - 0.2) & (others < points[mine].max(axis=0) + 0.2)).all(axis=1)
        others = others[close] if close.any() else others
        for start in range(0, len(mine), 128):
            chosen = mine[start:start + 128]
            gap = points[chosen][:, None] - others[None]
            out[chosen] = np.sqrt((gap * gap).sum(axis=2).min(axis=1))
    return out


def crossings(points, corners, axis, cell=0.03):
    """Whether each point is inside a mesh, by the winding of a ray from it along one axis.

    Triangles are sorted into columns first, so each point is tried only against its own column.
    """
    u, v = (axis + 1) % 3, (axis + 2) % 3
    base_u, base_v = points[:, u].min(), points[:, v].min()
    wide = int((points[:, u].max() - base_u) / cell) + 1
    tall = int((points[:, v].max() - base_v) / cell) + 1
    column = ((points[:, u] - base_u) / cell).astype(int) * tall + ((points[:, v] - base_v) / cell).astype(int)
    cu, cv = corners[:, :, u] - base_u, corners[:, :, v] - base_v
    near = ((cu.max(axis=1) >= 0) & (cu.min(axis=1) < wide * cell)
            & (cv.max(axis=1) >= 0) & (cv.min(axis=1) < tall * cell))
    cu, cv, ca = cu[near], cv[near], corners[near][:, :, axis]
    low_u = np.minimum(np.maximum((cu.min(axis=1) / cell).astype(int), 0), wide - 1)
    low_v = np.minimum(np.maximum((cv.min(axis=1) / cell).astype(int), 0), tall - 1)
    span_u = np.minimum(np.maximum((cu.max(axis=1) / cell).astype(int), 0), wide - 1) - low_u + 1
    span_v = np.minimum(np.maximum((cv.max(axis=1) / cell).astype(int), 0), tall - 1) - low_v + 1
    count = span_u * span_v
    which = np.repeat(np.arange(len(count)), count)
    order = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    columns = (low_u[which] + order // span_v[which]) * tall + low_v[which] + order % span_v[which]

    held = np.bincount(column, minlength=wide * tall)
    first = np.cumsum(held) - held
    by_column = np.argsort(column, kind="stable")
    pairs = held[columns]
    triangle = np.repeat(which, pairs)
    step = np.arange(pairs.sum()) - np.repeat(np.cumsum(pairs) - pairs, pairs)
    point = by_column[np.repeat(first[columns], pairs) + step]

    x, y, a = cu[triangle], cv[triangle], ca[triangle]
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    # A tiny shift keeps rays off shared edges.
    px, py = points[point, u] - base_u + 1.3e-6, points[point, v] - base_v + 2.7e-6
    real = np.abs(area) > 1e-12
    safe = np.where(real, area, 1.0)
    w1 = ((px - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (py - y[:, 0])) / safe
    w2 = ((x[:, 1] - x[:, 0]) * (py - y[:, 0]) - (px - x[:, 0]) * (y[:, 1] - y[:, 0])) / safe
    w0 = 1 - w1 - w2
    hit = real & (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
    hit &= w0 * a[:, 0] + w1 * a[:, 1] + w2 * a[:, 2] > points[point, axis]
    return np.bincount(point[hit], weights=np.sign(area[hit]), minlength=len(points)) != 0
