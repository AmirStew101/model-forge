"""The checks. Each takes a sampled Clip and records faults and numbers on it."""
from pathlib import Path

import numpy as np

import anatomy
import attacks
import collide
import glbread
from character import runs

UP = np.array([0.0, 1.0, 0.0])
# About how many points of a sliding foot's way are kept.
PATH_POINTS = 60


def legs_keyed(clip):
    """Whether this clip itself moves the legs."""
    return any(leg["hip"] in clip.keyed for leg in clip.character.config["legs"])


def limit_text(lo, hi):
    """A limit range as words; either end may be open."""
    if lo is None and hi is None:
        return "none"
    if hi is None:
        return ">= %g" % lo
    if lo is None:
        return "<= %g" % hi
    return "%g..%g" % (lo, hi)


def check_range(clip, check, label, values, lo, hi, tolerance, scale, unit="°", parts=None):
    """Fault when any sample leaves lo..hi by more than the tolerance; report the worst sample. parts: the bones at fault."""
    under = np.zeros_like(values) if lo is None else lo - values
    over = np.zeros_like(values) if hi is None else values - hi
    excess = np.maximum(under, over)
    worst = int(excess.argmax())
    if excess[worst] <= tolerance:
        return
    bad = runs(excess > tolerance)
    first, last = clip.frames[bad[0][0]], clip.frames[bad[-1][1]]
    text = "%s %.4g%s at f%g (limit %s; out f%g-%g)" % (
        label, values[worst], unit, clip.frames[worst], limit_text(lo, hi), first, last)
    clip.fault(check, 1 + excess[worst] / scale, text, clip.frames[worst], values[worst], limit_text(lo, hi),
               (first, last), parts, (clip.frames, values))


# 1. Joint limits ---------------------------------------------------------------------------------

def arm_limit(config, measure, bone):
    """The configured (lo, hi) of one arm measure, by joint position in the finger when it has one."""
    entry = config["arm_limits"].get(measure)
    if not isinstance(entry, dict):
        return entry
    for part, limit in entry.items():
        if part in bone:
            return limit
    return entry.get("default")


def tolerance_for(config, measure, limit):
    """Rounding and interpolation allowance for a measure."""
    allow = config["tolerance"]
    if measure == "wrist_ellipse":
        return allow["ellipse"], 0.1, ""
    if measure in ("spread_of_allowed", "tip_over_middle"):
        return allow["ratio"], 0.1, ""
    if measure == "elbow_own_side_mm":
        return allow["mm"], 50.0, " mm"
    if limit[0] == 0 and limit[1] == 0:
        return allow["zero_deg"], 10.0, "°"
    return allow["angle_deg"], 10.0, "°"


def joint_limits(clip):
    """Arms and hands against the limits table, bone slides, then any other joint the config limits."""
    character, config = clip.character, clip.character.config
    for arm in character.arms:
        if arm.bones["hand"] not in clip.keyed:
            continue
        for (measure, bone), values in arm.measure(clip.world).items():
            limit = arm_limit(config, measure, bone)
            clip.numbers.setdefault("joints", {})["%s %s" % (measure, bone)] = [
                round(float(values.min()), 3), round(float(values.max()), 3)]
            if limit is None:
                continue
            tolerance, scale, unit = tolerance_for(config, measure, limit)
            label = "%s %s" % (measure, bone)
            check_range(clip, "limit", label, values, limit[0], limit[1], tolerance, scale, unit)
        bone_slides(clip, arm)
    other_limits(clip)


def bone_slides(clip, arm):
    """Arm and finger bones turn but never move against their parent."""
    names = [arm.bones["fore"], arm.bones["hand"]] + list(arm.bones.get("thumb") or [])
    names += [bone for chain in arm.bones["fingers"].values() for bone in chain]
    index = [clip.character.bone_index(name) for name in names]
    offset = np.linalg.norm(clip.t[:, index] - clip.character.glb.rest_t[index], axis=2) * 1000
    worst = np.unravel_index(offset.argmax(), offset.shape)
    limit = clip.character.config["tolerance"]["mm"]
    if offset[worst] > limit:
        text = "%s slid %.2f mm off its joint at f%g (limit %g)" % (
            names[worst[1]], offset[worst], clip.frames[worst[0]], limit)
        over = np.flatnonzero(offset[:, worst[1]] > limit)
        clip.fault("limit", 1 + offset[worst] / 5, text, clip.frames[worst[0]], offset[worst], str(limit),
                   (clip.frames[over[0]], clip.frames[over[-1]]), [names[worst[1]]], (clip.frames, offset[:, worst[1]]))


def other_limits(clip):
    """Legs, spine, neck, tail and anything else listed under joint_limits: turn away from rest."""
    character = clip.character
    for group in character.config["joint_limits"]:
        for bone in group["bones"]:
            if bone not in clip.keyed:
                continue
            i = character.bone_index(bone)
            turned = glbread.quat_angle(clip.r[:, i], character.glb.rest_r[i][None])
            clip.numbers.setdefault("turn_from_rest", {})[bone] = round(float(turned.max()), 2)
            if group["from_rest_max_deg"] is not None:
                check_range(clip, "limit", "turn of " + bone, turned, None, group["from_rest_max_deg"],
                            character.config["tolerance"]["angle_deg"], 10.0, parts=[bone])


# 2. Hinge direction ------------------------------------------------------------------------------

def hinges(clip):
    """Knees bend the right way and toward the foot. Elbows are covered by the arm limits.

    The foot's direction is read from its side axis, which a pointed or flexed ankle leaves where it was.
    """
    if not legs_keyed(clip):
        return
    character, config = clip.character, clip.character.config
    rules, skeleton = config["knee"], character.skeleton
    for leg in config["legs"]:
        hip, knee, ankle = (clip.point(leg[k]) for k in ("hip", "knee", "ankle"))
        rest = [skeleton.point(leg[k]) for k in ("hip", "knee", "ankle")]
        axis = anatomy.unit(np.cross(anatomy.unit(rest[1] - rest[0]), anatomy.unit(rest[2] - rest[1])))
        hinge = anatomy.unit(skeleton.turn(leg["hip"], clip.world) @ (skeleton.turn(leg["hip"]).T @ axis))
        thigh, shin = anatomy.unit(knee - hip), anatomy.unit(ankle - knee)
        signed = np.degrees(np.arctan2((np.cross(thigh, shin) * hinge).sum(axis=1), (thigh * shin).sum(axis=1)))
        bend = np.degrees(np.arccos(np.clip((thigh * shin).sum(axis=1), -1, 1)))
        check_range(clip, "hinge", "bend of " + leg["knee"], signed, rules["bend"][0], rules["bend"][1],
                    config["tolerance"]["angle_deg"], 10.0, parts=[leg["knee"]])
        side = skeleton.turn(leg["ankle"], clip.world) @ (skeleton.turn(leg["ankle"]).T @ axis)
        side = side - shin * (side * shin).sum(axis=1)[:, None]
        projection = np.linalg.norm(side, axis=1)
        plane = anatomy.unit(np.cross(thigh, shin))
        off = np.degrees(np.arccos(np.clip((plane * anatomy.unit(side)).sum(axis=1), -1, 1)))
        readable = (bend > rules["min_bend_deg"]) & (projection > rules["min_foot_projection"])
        off = np.where(readable, off, 0)
        heading = floor_heading_error(thigh, shin, clip.axis(leg["toe"]))
        upright = anatomy.unit(ankle - hip)[:, 1] < -0.7
        worst = int(off.argmax())
        clip.numbers.setdefault("knee_off_foot_deg", {})[leg["knee"]] = {
            "off_foot": round(float(off[worst]), 2), "frame": float(clip.frames[worst]),
            "floor_heading_there": round(float(heading[worst]), 2), "upright_there": bool(upright[worst]),
            "unreadable_samples": int((~readable).sum()),
            "bend_range": [round(float(signed.min()), 2), round(float(signed.max()), 2)]}
        if off[worst] > rules["off_foot_max_deg"] + config["tolerance"]["angle_deg"]:
            text = "knee %s points %.1f° off its foot at f%g (limit %g)" % (
                leg["knee"], off[worst], clip.frames[worst], rules["off_foot_max_deg"])
            floor = np.where((off > rules["off_foot_max_deg"]) & upright, heading, 0)
            if floor.any():
                text += ", %.1f° between knee and toe seen from above" % floor.max()
            over = np.flatnonzero(off > rules["off_foot_max_deg"] + config["tolerance"]["angle_deg"])
            clip.fault("hinge", 1 + (off[worst] - rules["off_foot_max_deg"]) / 10, text, clip.frames[worst],
                       off[worst], str(rules["off_foot_max_deg"]), (clip.frames[over[0]], clip.frames[over[-1]]),
                       [leg["knee"]], (clip.frames, off))


def floor_heading_error(thigh, shin, toe):
    """Angle on the floor plane between where the knee bends and where the toe points."""
    forward = np.cross(np.cross(thigh, shin), UP)
    knee = np.arctan2(forward[:, 0], forward[:, 2])
    foot = np.arctan2(toe[:, 0], toe[:, 2])
    return np.abs((np.degrees(knee - foot) + 180) % 360 - 180)


# 3. Feet and floor -------------------------------------------------------------------------------

def event_frame(clip, name):
    """Frame of the first event with this name, or None; 'end' is the last frame."""
    if name == "end":
        return clip.end
    for event in clip.info.get("events", []):
        if event["event"] == name:
            return event["frame"]
    return None


def airborne(clip, frames):
    """Which of these frames fall in a window the config marks as a jump or dive."""
    out = np.zeros(len(frames), bool)
    for start, stop in clip.character.config["feet"]["airborne"].get(clip.name, []):
        a, b = event_frame(clip, start), event_frame(clip, stop)
        if a is None or b is None:
            clip.notes.append("airborne window %s..%s not found in events" % (start, stop))
            continue
        out |= (frames >= a - 1e-6) & (frames <= b + 1e-6)
    return out


def feet(clip):
    """No sliding planted foot, nothing through the floor, no floating on the ground."""
    if not legs_keyed(clip):
        return
    lowest_points(clip)
    if clip.name in clip.character.config["feet"]["sliding_clips"]:
        clip.notes.append("feet slide by design: slide not checked")
        return
    foot_slides(clip)


def surface_low(clip, surface):
    """Height over the floor of a surface's lowest vertex at the mesh samples, and that vertex's bone."""
    character = clip.character
    picked = clip.every(character.fps / character.config["mesh_hz"])
    low, bone = surface.lowest(clip.world[picked])
    return picked, low - character.config["floor_y"], bone


def lowest_points(clip):
    """Lowest skin vertex and lowest bone at every mesh sample against the floor."""
    character, rules = clip.character, clip.character.config["feet"]
    floor = character.config["floor_y"]
    picked, low, part = surface_low(clip, character.surface)
    frames = clip.frames[picked]
    bones = [i for i in character.joints if character.glb.names[i] not in rules["ignore_bones"]]
    heights = clip.world[picked][:, bones, 1, 3] - floor
    clip.numbers["lowest_skin_m"] = [round(float(low.min()), 4), round(float(low.max()), 4)]
    clip.numbers["lowest_bone_m"] = round(float(heights.min()), 4)

    under = low < -rules["below_floor_max_m"]
    if under.any():
        worst = int(low.argmin())
        spans = runs(under)
        names = sorted({character.glb.names[i] for i in part[under]})
        text = "skin %.3f m under the floor at f%g, on %s (limit %g; %s)" % (
            -low[worst], frames[worst], character.glb.names[part[worst]], rules["below_floor_max_m"],
            " ".join("f%g-%g" % (frames[a], frames[b]) for a, b in spans[:4]))
        if len(names) > 1:
            text += ", bones %s" % ", ".join(names[:6])
        clip.fault("floor", 1 - low[worst] / 0.02, text, frames[worst], low[worst],
                   str(-rules["below_floor_max_m"]), (frames[spans[0][0]], frames[spans[-1][1]]),
                   [character.glb.names[part[worst]]] + names, (frames, low), floor=floor)
    deepest = np.unravel_index(heights.argmin(), heights.shape)
    if heights[deepest] < -rules["below_floor_max_m"]:
        text = "bone %s %.3f m under the floor at f%g" % (
            character.glb.names[bones[deepest[1]]], -heights[deepest], frames[deepest[0]])
        clip.fault("floor", 1 - heights[deepest] / 0.02, text, frames[deepest[0]], heights[deepest],
                   parts=[character.glb.names[bones[deepest[1]]]], trace=(frames, heights[:, deepest[1]]), floor=floor)

    floating = (low > rules["float_max_m"]) & ~airborne(clip, frames)
    spans = [(a, b) for a, b in runs(floating) if (frames[b] - frames[a]) / character.fps >= rules["float_min_s"]]
    clip.numbers["floating_spans"] = [[float(frames[a]), float(frames[b]), round(float(low[a:b + 1].max()), 4)]
                                      for a, b in spans]
    if spans:
        highest = max((a + int(low[a:b + 1].argmax()) for a, b in spans), key=lambda sample: low[sample])
        height = float(low[highest])
        text = "body floats %.3f m off the floor, %s (limit %g)" % (
            height, " ".join("f%g-%g" % (frames[a], frames[b]) for a, b in spans[:4]), rules["float_max_m"])
        clip.fault("floor", 1 + (height - rules["float_max_m"]) / 0.05, text, frames[highest], height,
                   str(rules["float_max_m"]), (frames[spans[0][0]], frames[spans[-1][1]]), trace=(frames, low), floor=floor)


def travel(clip):
    """Metres the game carries the character forward by each sample, for clips animated in place."""
    speed = clip.character.config["feet"]["travel_mps"].get(clip.name, 0.0)
    return clip.frames / clip.character.fps * speed


def foot_slides(clip):
    """A foot whose sole or claws are on the floor neither creeps while still nor is dragged along."""
    character, rules = clip.character, clip.character.config["feet"]
    seconds = clip.frames / character.fps
    for leg in character.config["legs"]:
        toe = clip.point(leg["toe"])
        picked, low, _ = surface_low(clip, character.soles[leg["toe"]])
        clearance = np.interp(clip.frames, clip.frames[picked], low)
        ground = toe[:, [0, 2]].copy()
        ground[:, 1] += travel(clip)
        ahead = np.minimum(np.searchsorted(seconds, seconds + 1 / character.fps / 4), len(seconds) - 1)
        speed = np.linalg.norm(ground[ahead] - ground, axis=1) / np.maximum(seconds[ahead] - seconds, 1e-6)
        speed[ahead == np.arange(len(seconds))] = 0
        near = clearance <= rules["contact_m"]
        numbers = clip.numbers.setdefault("foot_on_floor", {}).setdefault(leg["toe"], {})
        for label, mask, limit in (("creep", near & (speed < rules["still_speed_mps"]), rules["creep_max_m"]),
                                   ("drag", near & (speed >= rules["still_speed_mps"]), rules["drag_max_m"])):
            worst, where, off, first, measured = 0.0, (0.0, 0.0), 0.0, 0, mask
            for a, b in runs(mask):
                stretch, start, settled = ground[a:b + 1], a, np.ones(b + 1 - a, bool)
                if label == "creep":
                    # Only while fully down: a soft touch-down or lift-off is not a slide.
                    height = clearance[a:b + 1]
                    settled = height <= height.min() + rules["settled_m"]
                    stretch, start = stretch[settled], a + int(settled.argmax())
                moved = float(np.linalg.norm(stretch - stretch[0], axis=1).max())
                if moved > worst:
                    worst, where, first = moved, (float(clip.frames[a]), float(clip.frames[b])), start
                    off = float(clearance[a:b + 1].max())
                    measured = np.zeros(len(mask), bool)
                    measured[a:b + 1] = settled
            numbers[label] = {"metres": round(worst, 4), "frames": where, "clearance_max_m": round(off, 4)}
            if worst > limit:
                text = "foot %s %ss %.3f m on the floor f%g-%g (limit %g)" % (
                    leg["toe"], label, worst, where[0], where[1], limit)
                down = (clip.frames >= clip.frames[first]) & (clip.frames <= where[1])
                clip.fault("slide", 1 + (worst - limit) / 0.05, text, where[0], worst, str(limit), where, [leg["toe"]],
                           (clip.frames, np.where(measured, np.linalg.norm(ground - ground[first], axis=1), 0)),
                           floor=character.config["floor_y"], path=foot_path(clip, ground, down))


def foot_path(clip, ground, down):
    """The way a foot goes over the ground while it is down: [frame, x, z] of some samples, and how fast the ground goes by."""
    picked = np.flatnonzero(down)
    picked = picked[::max(1, len(picked) // PATH_POINTS)]
    points = [[round(float(clip.frames[i]), 3), round(float(ground[i, 0]), 4), round(float(ground[i, 1]), 4)] for i in picked]
    return {"points": points, "metres_per_frame": clip.character.config["feet"]["travel_mps"].get(clip.name, 0.0)
            / clip.character.fps}


# 4. Pops -----------------------------------------------------------------------------------------

def one_frame_change(clip, steps):
    """Path length each bone covers in the one frame starting at every sample."""
    total = np.concatenate([np.zeros((1, steps.shape[1])), np.cumsum(steps, axis=0)])
    last_start = max(clip.end - 1, 0)
    starts = np.flatnonzero(clip.frames <= last_start + 1e-6)
    stops = np.minimum(np.searchsorted(clip.frames, clip.frames[starts] + 1 - 1e-4), len(clip.frames) - 1)
    return total[stops] - total[starts], clip.frames[starts]


def pops(clip):
    """Largest turn and move of any bone within one frame, and one-frame spikes."""
    character, rules = clip.character, clip.character.config["pops"]
    joints = character.joints
    turn = glbread.quat_angle(clip.r[1:, joints], clip.r[:-1, joints])
    # A twist or share bone often turns against its parent; what shows is how it turns in the world.
    helpers = [k for k, i in enumerate(joints) if any(mark in character.glb.names[i] for mark in rules["helper_bones"])]
    turn[:, helpers] = world_turn(clip, [joints[k] for k in helpers])
    places = clip.world[:, :, :3, 3][:, joints]
    move = np.linalg.norm(places[1:] - places[:-1], axis=2)
    for label, steps, limit, unit in (("turns", turn, rules["rotation_deg_per_frame"], "°"),
                                      ("moves", move, rules["position_m_per_frame"], " m")):
        change, starts = one_frame_change(clip, steps)
        peak, when = change.max(axis=0), change.argmax(axis=0)
        order = np.argsort(peak)[::-1][:3]
        clip.numbers.setdefault("pops", {})[label] = [
            {"bone": character.glb.names[joints[j]], "per_frame": round(float(peak[j]), 3),
             "per_second": round(float(peak[j] * character.fps), 1), "frame": float(starts[when[j]])}
            for j in order]
        for j in np.flatnonzero(peak > limit):
            over = np.flatnonzero(change[:, j] > limit)
            text = "%s %s %.3g%s in one frame at f%g (limit %g)" % (
                character.glb.names[joints[j]], label, peak[j], unit, starts[when[j]], limit)
            clip.fault("pop", peak[j] / limit, text, starts[when[j]], peak[j], str(limit),
                       (starts[over[0]], starts[over[-1]] + 1), [character.glb.names[joints[j]]], (starts, change[:, j]))
        if label == "turns":
            spikes(clip, change, starts, rules)


def spikes(clip, change, starts, rules):
    """A bone that jumps in one frame while barely moving in the frames either side."""
    if clip.end < 2:
        return
    before = np.minimum(np.searchsorted(starts, starts - 1 - 1e-4), len(starts) - 1)
    after = np.minimum(np.searchsorted(starts, starts + 1 - 1e-4), len(starts) - 1)
    around = np.maximum(np.where((starts >= 1 - 1e-4)[:, None], change[before], 0),
                        np.where((starts + 1 <= starts[-1] + 1e-4)[:, None], change[after], 0))
    spike = (change > rules["spike_deg"]) & (change > rules["spike_ratio"] * np.maximum(around, 1.0))
    for j in np.flatnonzero(spike.any(axis=0)):
        found = np.where(spike[:, j], change[:, j], 0)
        i = int(found.argmax())
        name = clip.character.glb.names[clip.character.joints[j]]
        text = "%s jumps %.0f° in the frame from f%g with %.1f° around it (limit %g° at %gx)" % (
            name, change[i, j], starts[i], around[i, j], rules["spike_deg"], rules["spike_ratio"])
        over = np.flatnonzero(spike[:, j])
        clip.fault("pop", 1 + change[i, j] / rules["spike_deg"] / 2, text, starts[i], change[i, j],
                   str(rules["spike_deg"]), (starts[over[0]], starts[over[-1]] + 1), [name], (starts, change[:, j]))


def world_turn(clip, nodes):
    """Degrees each node turns in the world from one sample to the next."""
    turns = anatomy.turns(clip.world[:, nodes])
    step = np.swapaxes(turns[:-1], -1, -2) @ turns[1:]
    skew = np.stack([step[..., 2, 1] - step[..., 1, 2], step[..., 0, 2] - step[..., 2, 0],
                     step[..., 1, 0] - step[..., 0, 1]], axis=-1)
    trace = step[..., 0, 0] + step[..., 1, 1] + step[..., 2, 2]
    return np.degrees(np.arctan2(np.linalg.norm(skew, axis=-1) / 2, (trace - 1) / 2))


# 5 and 6. Joins and loops ------------------------------------------------------------------------

def parse_join(text):
    """'clip / 12' or 'clip @ 12' as (clip, frame); None for prose."""
    name, _, frame = text.replace("@", "/").partition("/")
    name, frame = name.strip(), frame.strip()
    if " " in name or (frame and not frame.replace(".", "").isdigit()):
        return None
    return name, float(frame) if frame else None


def pose_gap(clip, frame, other, other_frame):
    """Largest rotation (degrees) and world position (metres) difference between two poses."""
    character = clip.character
    r_a, _, world_a = character.pose(clip.name, [frame])
    r_b, _, world_b = character.pose(other, [other_frame])
    bones = [i for i in character.joints if i in set(character.body_bones.tolist())]
    turn = glbread.quat_angle(r_a[0, bones], r_b[0, bones])
    move = np.linalg.norm(world_a[0][bones, :3, 3] - world_b[0][bones, :3, 3], axis=1)
    return (float(turn.max()), character.glb.names[bones[turn.argmax()]],
            float(move.max()), character.glb.names[bones[move.argmax()]])


def stance(character, gun):
    """The stance clip and frame for a gun held, from the config."""
    entry = character.config["joins"]["stances"].get(gun or "")
    if entry and entry[0] in character.glb.animations:
        return entry[0], entry[1]
    return None


def start_source(clip):
    """What the clip's first pose follows: join_from, entry, from_clip, else the stance of its first gun."""
    character, info = clip.character, clip.info
    for key in ("join_from", "entry"):
        if info.get(key) and parse_join(info[key]):
            return parse_join(info[key])
    name = info.get("from_clip")
    if name in character.glb.animations:
        return name, None
    return stance(character, info.get("initial_gun_both"))


def end_target(clip):
    """What the clip's last pose leads into: join_to, first exit, to_clip, else the stance of its gun."""
    character, info = clip.character, clip.info
    if info.get("join_to") and parse_join(info["join_to"]):
        return parse_join(info["join_to"])
    for text in info.get("exits", [])[:1]:
        parsed = parse_join(text)
        if parsed and parsed[1] is not None:
            return parsed
    name = info.get("to_clip")
    if name in character.glb.animations:
        entry = parse_join(info.get("entry", ""))
        if entry and entry[0] == name and entry[1] is not None:
            return entry
        return name, 0.0
    return stance(character, info.get("final_gun_both"))


def report_join(clip, check, label, frame, other, other_frame):
    """Compare one pose pair and record it, faulting past the limits."""
    character, rules = clip.character, clip.character.config["joins"]
    if other not in character.glb.animations:
        clip.fault("join", 50, "%s needs clip %s, which is not in the file" % (label, other))
        return
    if other_frame is None:
        other_frame = character.length(other)
    degrees, turned, metres, moved = pose_gap(clip, frame, other, other_frame)
    clip.numbers.setdefault("joins", []).append(
        {"where": label, "frame": frame, "other": other, "other_frame": other_frame,
         "degrees": round(degrees, 3), "turned_bone": turned, "metres": round(metres, 4), "moved_bone": moved})
    if degrees > rules["max_deg"] or metres > rules["max_m"]:
        text = "%s f%g vs %s f%g: %.1f° (%s), %.3f m (%s) (limit %g°, %g m)" % (
            label, frame, other, other_frame, degrees, turned, metres, moved, rules["max_deg"], rules["max_m"])
        severity = 1 + max(degrees / rules["max_deg"], metres / rules["max_m"]) / 5
        clip.fault(check, severity, text, frame, degrees, str(rules["max_deg"]))


def joins(clip):
    """First pose against what comes before, last pose against what follows, and branch events."""
    if clip.kind == "face":
        return
    source, target = start_source(clip), end_target(clip)
    if source and source[0] != clip.name:
        report_join(clip, "join", "start", 0.0, source[0], source[1])
    if target and target[0] != clip.name and not clip.info.get("loop"):
        report_join(clip, "join", "end", clip.end, target[0], target[1])
    for event in clip.info.get("events", []):
        if "target_clip" in event and "target_frame" in event and not event.get("blend"):
            label = "%s branch" % event["event"]
            report_join(clip, "join", label, event["frame"], event["target_clip"], event["target_frame"])


def loops(clip):
    """A looping clip ends on its first pose."""
    looping = clip.info.get("loop") or clip.name in clip.character.config["joins"]["loops"]
    if looping and clip.kind != "face":
        report_join(clip, "loop", "loop seam", 0.0, clip.name, clip.end)


# 7. Weapons --------------------------------------------------------------------------------------

def names_a_shot(event):
    """Whether an event is a shot or a stream that says which hands hold which gun."""
    return event["event"] in ("gun_fire", "stream_start") and "hands" in event and "gun" in event


def shot_frames(clip):
    """(frame, hand, gun) of every shot, and of every frame a stream is on."""
    events = clip.info.get("events", [])
    shots = []
    for event in events:
        if not names_a_shot(event):
            continue
        frames = [event["frame"]]
        if event["event"] == "stream_start":
            stops = [e["frame"] for e in events if e["event"] == "stream_end" and e["frame"] > event["frame"]]
            stop = min(stops) - 1 if stops else clip.end
            frames = list(range(int(event["frame"]), int(stop) + 1))
        shots += [(frame, hand, event["gun"]) for frame in frames for hand in event["hands"]]
    return shots


def gun_matrix(clip, frame, hand, gun):
    """World matrix of a gun at a frame: hand bone world times the events.json attachment."""
    character = clip.character
    mount = character.config["weapons"]["mounts"].get(gun)
    attach_gun, attach_hand = mount.split("/") if mount else (gun, "hand." + hand)
    attach = np.array(character.events["attachments"][attach_gun][attach_hand])
    _, _, world = character.pose(clip.name, [frame])
    return world[0, character.bone_index(attach_hand)] @ attach, attach_gun


def aim_at(clip, frame, muzzle, bore):
    """How far a shot is off its target: (amount, limit, words) by the clip's aim mode."""
    character, rules = clip.character, clip.character.config["weapons"]
    aim = rules["aim"].get(clip.name, {"mode": "player"})
    mode = aim["mode"]
    floor = character.config["floor_y"]
    if mode in ("feet", "lane"):
        if bore[1] >= -0.01:
            return 99.0, 0.0, "barrel does not point at the floor"
        hit = muzzle + bore * (floor - muzzle[1]) / bore[1]
        if mode == "feet":
            reach = float(np.hypot(hit[0], hit[2]))
            return reach, aim["within_m"], "hits the floor %.2f m from the root (limit %g)" % (reach, aim["within_m"])
        side = float(abs(hit[0])) if hit[2] > 0 else 99.0
        return side, aim["half_width_m"], "hits the floor %.2f m off the lane, %.1f m ahead (limit %g)" % (
            side, hit[2], aim["half_width_m"])
    if mode == "sweep":
        pitch = float(abs(np.degrees(np.arcsin(np.clip(bore[1], -1, 1)))))
        return pitch, aim["max_pitch_deg"], "sweep barrel %.1f° off level (limit %g)" % (pitch, aim["max_pitch_deg"])
    if mode == "bone":
        _, _, world = character.pose(clip.name, [frame])
        matrix = world[0, character.bone_index(aim["bone"])]
        target = matrix[:3, :3] @ np.array(aim["offset"]) + matrix[:3, 3]
        along = max(float((target - muzzle) @ bore), 0.0)
        miss = float(np.linalg.norm(muzzle + bore * along - target))
        return miss, aim["within_m"], "barrel passes %.2f m from the %s target (limit %g)" % (
            miss, aim["bone"], aim["within_m"])
    wanted = rules["target"]
    x, distance = aim.get("x", wanted["x"]), aim.get("distance", wanted["distance"])
    low, high = (floor + h for h in wanted["height"])
    heights = np.linspace(low, high, 46)
    to = np.stack([np.full(46, x), heights, np.full(46, distance)], axis=1) - muzzle
    errors = np.degrees(np.arccos(np.clip(anatomy.unit(to) @ bore, -1, 1)))
    best = int(errors.argmin())
    error = float(errors[best])
    return error, rules["aim_max_deg"], "aims %.1f° off the player at (%g, %.2f, %g) (limit %g)" % (
        error, x, heights[best], distance, rules["aim_max_deg"])


def weapons(clip):
    """Barrel direction and roll on every shot frame."""
    rules = clip.character.config["weapons"]
    aim_faults, roll_faults = [], []
    for frame, hand, gun in shot_frames(clip):
        if rules["mounts"].get(gun, gun).split("/")[0] not in rules["guns"]:
            clip.notes.append("no shape for %s in the config: its aim is not checked" % gun)
            continue
        matrix, held = gun_matrix(clip, frame, hand, gun)
        shape = rules["guns"][held]
        basis = matrix[:3, :3] / np.linalg.norm(matrix[:3, :3], axis=0)
        bore = basis @ np.array(shape["bore"], float)
        up = basis @ np.array(shape["up"], float)
        muzzle = matrix[:3, :3] @ np.array(shape["muzzle"]) + matrix[:3, 3]
        amount, limit, words = aim_at(clip, frame, muzzle, bore)
        level_up = UP - bore * bore[1]
        roll = float("nan")
        if np.linalg.norm(level_up) > 0.05:
            level_up = level_up / np.linalg.norm(level_up)
            roll = float(np.degrees(np.arctan2(np.cross(level_up, up) @ bore, level_up @ up)))
        clip.numbers.setdefault("shots", []).append(
            {"frame": frame, "hand": hand, "gun": gun, "muzzle": np.round(muzzle, 3).tolist(),
             "pitch_deg": round(float(np.degrees(np.arcsin(np.clip(bore[1], -1, 1)))), 2),
             "yaw_deg": round(float(np.degrees(np.arctan2(bore[0], bore[2]))), 2),
             "roll_deg": round(roll, 3), "aim": words, "aim_value": round(amount, 3)})
        if amount > limit:
            aim_faults.append((amount / max(limit, 1e-6), frame, hand, gun, amount, words, limit))
        if abs(roll) > rules["roll_max_deg"]:
            roll_faults.append((abs(roll), frame, hand, gun))
    for hand, gun in sorted({(f[2], f[3]) for f in aim_faults}):
        mine = [f for f in aim_faults if f[2:4] == (hand, gun)]
        ratio, frame, _, _, amount, words, limit = max(mine)
        frames = sorted({f[1] for f in mine})
        text = "%s %s %s at f%g (%d shot frames off, f%g-%g)" % (hand, gun, words, frame, len(frames),
                                                                 frames[0], frames[-1])
        clip.fault("aim", ratio, text, frame, amount, str(limit), (frames[0], frames[-1]), [holding_bone(rules, hand, gun)])
    for hand, gun in sorted({(f[2], f[3]) for f in roll_faults}):
        mine = [f for f in roll_faults if f[2:4] == (hand, gun)]
        roll, frame = max(mine)[:2]
        frames = sorted({f[1] for f in mine})
        listed = ",".join("%g" % f for f in frames) if len(frames) <= 8 else "%g-%g" % (frames[0], frames[-1])
        text = "%s %s rolled %.1f° about its barrel at f%g (limit %g; frames %s)" % (
            hand, gun, roll, frame, rules["roll_max_deg"], listed)
        clip.fault("roll", 1 + (roll - rules["roll_max_deg"]) / 10, text, frame, roll, str(rules["roll_max_deg"]),
                   (frames[0], frames[-1]), [holding_bone(rules, hand, gun)])


def holding_bone(rules, hand, gun):
    """The hand bone that holds a gun, as gun_matrix takes it."""
    return rules["mounts"].get(gun, "%s/hand.%s" % (gun, hand)).split("/")[1]


# 8. Jaw ------------------------------------------------------------------------------------------

def jaw_opening(clip):
    """Degrees the jaw is open from the shut rotation at every sample, and its turn about other axes."""
    rules = clip.character.config["jaw"]
    q = clip.r[:, clip.character.bone_index(rules["bone"])]
    x, y, z, w = (-rules["shut"][0], -rules["shut"][1], -rules["shut"][2], rules["shut"][3])
    rx = w * q[:, 0] + x * q[:, 3] + y * q[:, 2] - z * q[:, 1]
    ry = w * q[:, 1] - x * q[:, 2] + y * q[:, 3] + z * q[:, 0]
    rz = w * q[:, 2] + x * q[:, 1] - y * q[:, 0] + z * q[:, 3]
    rw = w * q[:, 3] - x * q[:, 0] - y * q[:, 1] - z * q[:, 2]
    sign = np.where(rw < 0, -1.0, 1.0)
    opening = np.degrees(2 * np.arctan2(sign * rx, sign * rw)) * rules["open_sign"]
    other = np.degrees(2 * np.arcsin(np.clip(np.hypot(ry, rz), 0, 1)))
    return opening, other


def jaw(clip):
    """Opening against the limit on every frame; shut at rest outside face and bite clips."""
    rules = clip.character.config["jaw"]
    if not rules["bone"]:
        return
    opening, other = jaw_opening(clip)
    clip.numbers["jaw_deg"] = {"min": round(float(opening.min()), 2), "max": round(float(opening.max()), 2),
                               "first": round(float(opening[0]), 2), "last": round(float(opening[-1]), 2),
                               "other_axes_max": round(float(other.max()), 3)}
    allow = clip.character.config["tolerance"]["angle_deg"]
    check_range(clip, "jaw", "jaw opening", opening, -rules["shut_tolerance_deg"], rules["max_deg"], allow, 5.0,
                parts=[rules["bone"]])
    if other.max() > rules["shut_tolerance_deg"]:
        worst = int(other.argmax())
        clip.fault("jaw", 1 + other[worst] / 10, "jaw turns %.1f° off its hinge at f%g" % (
            other[worst], clip.frames[worst]), clip.frames[worst], other[worst], parts=[rules["bone"]],
            trace=(clip.frames, other))
    if clip.name in rules["bite_clips"]:
        return
    if clip.kind == "face":
        ends = [(0.0, opening[0]), (clip.end, opening[-1])]
        frame, value = max(ends, key=lambda item: abs(item[1]))
        where = "rest ends"
    else:
        worst = int(np.abs(opening).argmax())
        frame, value, where = clip.frames[worst], opening[worst], "rest"
    if abs(value) > rules["shut_tolerance_deg"]:
        wide = clip.frames[np.abs(opening) > rules["shut_tolerance_deg"]]
        clip.fault("jaw", 1 + abs(value) / 5, "jaw not shut at %s: open %.1f° at f%g (limit %g)" % (
            where, value, frame, rules["shut_tolerance_deg"]), frame, value, str(rules["shut_tolerance_deg"]),
            (wide[0], wide[-1]), [rules["bone"]], (clip.frames, opening))


# 9. Tell -----------------------------------------------------------------------------------------

def first_movement(clip):
    """First frame any body bone has clearly left the first pose, or None."""
    character, rules = clip.character, clip.character.config["tell"]
    bones = character.body_bones
    turned = glbread.quat_angle(clip.r[:, bones], clip.r[:1, bones]).max(axis=1)
    places = clip.world[:, :, :3, 3][:, bones]
    moved = np.linalg.norm(places - places[:1], axis=2).max(axis=1)
    hit = np.flatnonzero((turned > rules["moved_deg"]) | (moved > rules["moved_m"]))
    return None if len(hit) == 0 else float(clip.frames[hit[0]])


def strike_onset(clip, bone, hit_frame):
    """When the hitting part started the motion it hits with, and when it first moved at all."""
    seconds = clip.frames / clip.character.fps
    point = clip.point(bone)
    quarter_back = np.searchsorted(seconds, seconds - 0.25 / clip.character.fps)
    behind = np.minimum(quarter_back, np.maximum(np.arange(len(seconds)) - 1, 0))
    velocity = (point - point[behind]) / np.maximum(seconds - seconds[behind], 1e-6)[:, None]
    window = (clip.frames >= hit_frame) & (clip.frames <= hit_frame + 4)
    direction = anatomy.unit(velocity[window].mean(axis=0))
    along = velocity @ direction
    near = np.flatnonzero((clip.frames >= hit_frame - 2) & (clip.frames <= hit_frame + 4))
    peak = int(near[along[near].argmax()])
    start = peak
    while start > 0 and along[start - 1] > 0.2 * along[peak]:
        start -= 1
    away = np.flatnonzero(np.linalg.norm(point - point[0], axis=1) > clip.character.config["tell"]["moved_m"])
    moved = None if len(away) == 0 else float(clip.frames[away[0]])
    return float(clip.frames[start]), moved, float(along[peak])


def tell(clip):
    """The warning before a hit, once per attack, and the hitting limb's wind-up.

    An attack of one clip is warned from the first clear movement. An attack across several clips is
    warned from the start of its first clip, and only the clip holding its first hit is judged.
    """
    character, rules, fps = clip.character, clip.character.config["tell"], clip.character.fps
    found = attacks.windows(character, clip.name)
    if not found:
        return
    chain, label, how = attacks.attack(character, clip.name)
    offset, chained = dict(chain)[clip.name], len(chain) > 1
    remark_parts(clip, found)
    if chained:
        clip.remarks.append("one attack '%s' (%s): %s" % (label, how, " > ".join(member for member, _ in chain)))
    travelled = attacks.travel_span(character, chain, clip.name)
    for window in found:
        if window["kind"] == "body":
            body_window(clip, window, offset, travelled)

    first = found[0]
    hits = [(at + theirs[0]["start"], member) for member, at in chain
            for theirs in [attacks.windows(character, member)] if theirs]
    numbers = {"kind": first["kind"], "parts": first["bones"], "part_named_by": first["source"],
               "attack": [member for member, _ in chain], "first_hit_frame": first["start"]}
    clip.numbers["tell"] = numbers
    if chained and min(hits)[1] != clip.name:
        clip.remarks.append("its warning is judged on %s" % min(hits)[1])
        return
    hit_frame = first["start"]
    if chained:
        start = 0.0 - offset
    else:
        start = first_movement(clip)
        start = hit_frame if start is None else min(start, hit_frame)
    seconds = (hit_frame - start) / fps
    numbers.update({"warning_from_frame": start, "tell_s": round(seconds, 3),
                    "from_clip_start_s": round(hit_frame / fps, 3)})
    needed = rules["min_tell_s"].get(first["kind"], rules["min_tell_s"].get("unnamed", 0.5))
    part_words = ""
    bones = [bone for bone in first["bones"] if bone in character.glb.index]
    if bones and first["kind"] not in ("body", "gun", "stream"):
        part = max(bones, key=lambda bone: depth_of(character, bone))
        onset, moved, speed = strike_onset(clip, part, hit_frame)
        windup = (onset - start) / fps
        numbers.update({"part": part, "part_first_moves_frame": moved, "strike_starts_frame": onset,
                        "windup_s": round(windup, 3), "strike_speed_mps": round(speed, 2)})
        part_words = "; %s first moves f%g, strikes from f%g" % (part, -1 if moved is None else moved, onset)
        if windup < rules["min_windup_s"]:
            text = "%s already striking %.2f s after the first movement (limit %g; %s first moves f%g, strikes from f%g)" % (
                part, max(windup, 0), rules["min_windup_s"], part, -1 if moved is None else moved, onset)
            clip.fault("tell", 2 + (rules["min_windup_s"] - windup) / 0.1, text, onset, windup,
                       str(rules["min_windup_s"]), (min(start, onset), hit_frame), [part])
    if seconds >= needed:
        return
    if chained:
        text = "attack '%s' warns %.2f s for %s (limit %g; from the start of %s to the first hit at %s f%g)" % (
            label, seconds, first["kind"], needed, chain[0][0], clip.name, hit_frame)
    else:
        text = "tell %.2f s for %s (limit %g; first moves f%g, hits f%g = %.2f s from clip start%s)" % (
            seconds, "a hit that names no part" if first["kind"] == "unnamed" else first["kind"], needed,
            start, hit_frame, hit_frame / fps, part_words)
    clip.fault("tell", 2 + (needed - seconds) / 0.1, text, hit_frame, seconds, str(needed),
               (max(start, 0), hit_frame), bones)


def depth_of(character, bone):
    """How many bones lie above this one."""
    node, depth = character.glb.index[bone], 0
    while character.glb.parent[node] >= 0:
        node, depth = character.glb.parent[node], depth + 1
    return depth


def remark_parts(clip, found):
    """Say which windows the events file gives no part for, and where one was taken from instead."""
    for window in found:
        span = "%s f%g-%g" % (window["event"], window["start"], window["end"])
        if window["kind"] == "unnamed":
            shot = any(w["kind"] in ("gun", "stream") and w["start"] == window["start"] for w in found)
            clip.remarks.append("%s names no part in the events or config: no part test%s" % (
                span, "; a shot opens on the same frame" if shot else ""))
        elif window["source"] == "config clip_parts":
            clip.remarks.append("%s names no part in the events file; %s taken from the config" % (
                span, ", ".join(window["bones"])))


def body_window(clip, window, offset, travelled):
    """A window on the whole body: the character has to be travelling while it is open, or driving into the travel."""
    character = clip.character
    needed = character.config["tell"]["body_advance_m"]
    bones = [bone for bone in window["bones"] if bone in character.glb.index]
    if not bones:
        return
    a, b = window["start"], window["end"]
    words = "body window f%g-%g" % (a, b)
    text, value = None, None
    if travelled:
        first, last = travelled
        if offset + b > last + 0.5:
            value = offset + b - last
            text = "%s stays open %g frames after the travel stops" % (words, value)
        elif offset + b < first - 0.5:
            value = first - offset - b
            text = "%s closes %g frames before the travel starts" % (words, value)
        elif offset + a < first - 0.5:
            value = attacks.advance(clip, bones, a, first - offset)
            if value < needed:
                text = "%s opens %g frames before the travel starts and the named parts advance only %.2f m (limit %g)" % (
                    words, first - offset - a, value, needed)
    else:
        value = attacks.advance(clip, bones, a, b)
        if value < needed:
            text = "%s is open without any travel: the named parts advance %.2f m (limit %g)" % (
                words, value, needed)
    clip.numbers.setdefault("body_windows", []).append(
        {"window": [a, b], "attack_frames": [offset + a, offset + b], "travel": travelled})
    if text:
        clip.fault("tell", 10, text, a, value, str(needed), (a, b), bones)


# 10. Kinds ---------------------------------------------------------------------------------------

def kinds(clip):
    """A clip keys all the bones of its kind and no others, with no single-key channel."""
    character, config = clip.character, clip.character.config
    own = character.glb.animations[clip.name]
    single = sorted({"%s.%s" % (character.glb.names[node], path) for (node, path), track in own.items()
                     if len(track[0]) < 2})
    if single:
        clip.fault("kind", 20, "%d channels with a single key, e.g. %s" % (len(single), single[0]))
    sets = character.events.get("bone_sets")
    rule = config["kinds"].get(clip.kind)
    if not sets or not rule:
        clip.notes.append("kind or bone sets missing from events: bone ownership not checked")
        return
    wanted = set(rule.get("bones", []))
    for name in rule.get("sets", []):
        wanted |= set(sets.get(name, []))
    allowed = wanted | set(rule.get("optional", []))
    mesh_nodes = {i for i, node in enumerate(character.glb.doc["nodes"]) if "mesh" in node}
    turned = {character.glb.names[node] for node, path in own if path == "rotation"}
    any_path = {character.glb.names[node] for node, path in own if path != "weights" and node not in mesh_nodes}
    missing, extra = sorted(wanted - turned), sorted(any_path - allowed)
    clip.numbers["keys"] = {"channels": len(own), "bones": len(any_path), "missing": missing, "extra": extra}
    if missing:
        clip.fault("kind", 20, "%s clip leaves %d of its bones unkeyed, e.g. %s" % (
            clip.kind, len(missing), ", ".join(missing[:3])))
    if extra:
        clip.fault("kind", 20, "%s clip keys %d bones outside its kind, e.g. %s" % (
            clip.kind, len(extra), ", ".join(extra[:3])))


# 11. Events --------------------------------------------------------------------------------------

def events(clip):
    """Frames inside the clip, windows in order, a gun in the hand at every shot."""
    info, config = clip.info, clip.character.config
    if not info:
        clip.fault("events", 30, "no entry in the events file")
        return
    listed = info.get("events", [])
    last = info.get("last_frame")
    if last is not None and abs(clip.end - last) > 0.5:
        clip.fault("events", 30, "animation ends at f%g but events say last frame %g" % (clip.end, last))
    for event in listed:
        if not 0 <= event["frame"] <= clip.end + 1e-3:
            clip.fault("events", 30, "%s at f%g is outside 0..%g" % (event["event"], event["frame"], clip.end))
    for start, stop in config["windows"]:
        opens = sorted(e["frame"] for e in listed if e["event"] == start)
        closes = sorted(e["frame"] for e in listed if e["event"] == stop)
        continued = stop in config["may_continue"] and closes and not opens
        running = info.get("loop") and opens and not closes
        if continued or running:
            continue
        if len(opens) != len(closes) or any(a >= b for a, b in zip(opens, closes)):
            clip.fault("events", 30, "window %s %s / %s %s does not open before it closes" % (
                start, opens, stop, closes))
    for bone in (info.get("contact_damage") or {}).get("parts", []):
        if bone not in clip.character.glb.index:
            clip.fault("events", 30, "contact_damage names '%s', which is no bone of this character" % bone)
    held = guns_held(clip)
    for event in listed:
        if not names_a_shot(event):
            continue
        for hand in event["hands"]:
            shown = held(event["frame"], hand)
            if shown != event["gun"]:
                clip.fault("events", 30, "%s at f%g: %s hand shows %s, not a %s" % (
                    event["event"], event["frame"], hand, shown or "no gun", event["gun"]))


def guns_held(clip):
    """A function giving the gun shown in a hand at a frame, from the vanish and appear events."""
    info = clip.info
    if "initial_gun_both" in info:
        first = info["initial_gun_both"]
    else:
        before = start_source(clip)
        first = clip.character.info(before[0]).get("final_gun_both") if before else None

    def held(frame, hand):
        """Gun in one hand once every event up to this frame has run."""
        gun = first
        for event in sorted(info.get("events", []), key=lambda e: e["frame"]):
            if event["frame"] > frame or hand not in event.get("hands", []):
                continue
            if event["event"] == "gun_vanish":
                gun = None
            elif event["event"] == "gun_appear" and "gun" in event:
                gun = event["gun"]
        return gun

    return held


# 12. Limbs and guns through the body ---------------------------------------------------------------

def gun_points(character, name):
    """Points of one gun model in its own space, thinned to the config's spacing."""
    if name not in character.gun_points:
        path = character.config["collision"]["guns"].get(name)
        if not path or not Path(path).is_file():
            character.gun_points[name] = None
            return None
        model = glbread.Glb(path)
        world = model.rest_world()
        places = []
        for i, node in enumerate(model.doc["nodes"]):
            if "mesh" not in node:
                continue
            for primitive in model.doc["meshes"][node["mesh"]]["primitives"]:
                points = model.accessor(primitive["attributes"]["POSITION"])
                places.append(points @ world[i, :3, :3].T + world[i, :3, 3])
        places = np.concatenate(places)
        keys = np.floor(places / character.config["collision"]["point_spacing_m"]).astype(int)
        character.gun_points[name] = places[np.unique(keys, axis=0, return_index=True)[1]]
    return character.gun_points[name]


def held_guns(clip, picked):
    """(name, holding parts, world points, shown) for every gun a hand holds in these samples."""
    character = clip.character
    if not character.events_path:
        clip.notes.append("no events file: guns not tested against the body")
        return []
    held, out = guns_held(clip), []
    for hand in ("L", "R"):
        shown_guns = [held(frame, hand) for frame in clip.frames[picked]]
        for gun in sorted({g for g in shown_guns if g}):
            mount = character.config["weapons"]["mounts"].get(gun)
            model, holder = mount.split("/") if mount else (gun, "hand." + hand)
            points = gun_points(character, model)
            if points is None or model not in character.events.get("attachments", {}):
                clip.notes.append("no model or attachment for %s: not tested against the body" % gun)
                continue
            attach = np.array(character.events["attachments"][model][holder])
            matrix = clip.world[picked, character.bone_index(holder)] @ attach
            places = points @ np.swapaxes(matrix[:, :3, :3], 1, 2) + matrix[:, None, :3, 3]
            side = holder.split(".")[1]
            holding = ["hand." + side, "forearm." + side]
            if gun in character.events and "support" in character.events[gun]:
                other = character.events[gun]["support"].split(".")[1]
                holding += ["hand." + other, "forearm." + other]
            out.append(("%s %s" % (hand, gun), tuple(holding), places, np.array([g == gun for g in shown_guns])))
    return out


def through(clip):
    """No limb or gun goes deeper than the tolerance into another part of the body."""
    character = clip.character
    rules = character.config["collision"]
    if not rules["parts"]:
        clip.notes.append("no collision parts in the config: parts passing through each other not tested")
        return
    if clip.kind == "legs" and clip.info.get("companion") in character.glb.animations:
        clip.notes.append("body contact is tested on %s, which plays these legs" % clip.info["companion"])
        return
    picked = clip.every(character.fps / rules["sample_hz"])
    frames = clip.frames[picked]
    found = collide.penetrations(character.body(), clip.world[picked], held_guns(clip, picked))
    pairs = {}
    for key, series in found.items():
        key = tuple(sorted(key))
        pairs[key] = np.maximum(pairs.get(key, 0), series)
    clip.numbers["inside_m"] = {"%s / %s" % key: round(float(series.max()), 4) for key, series in pairs.items()}
    for (first, second), series in sorted(pairs.items()):
        soft = first in rules["soft_parts"] or second in rules["soft_parts"]
        limit = rules["tolerance_m"]["soft" if soft else "limb"]
        over = series > limit
        if not over.any():
            continue
        worst = int(series.argmax())
        spans = runs(over)
        text = "%s and %s %.1f cm into each other at f%g (limit %g cm; %s%s)" % (
            first, second, series[worst] * 100, frames[worst], limit * 100,
            " ".join("f%g-%g" % (frames[a], frames[b]) for a, b in spans[:4]), " ..." if len(spans) > 4 else "")
        clip.fault("through", 1 + (series[worst] - limit) / 0.03, text, frames[worst], series[worst], str(limit),
                   (frames[spans[0][0]], frames[spans[-1][1]]), bones_of(character, first) + bones_of(character, second),
                   (frames, series))


def bones_of(character, name):
    """The bones of a collision part, or the hand that holds a gun."""
    rules = character.config["collision"]
    if name in rules["parts"]:
        return [character.glb.names[i] for i in character.body().nodes_of(name) if i in character.joints]
    hand, gun = name.split(" ", 1)
    return [holding_bone(character.config["weapons"], hand, gun)]


BODY_CHECKS = [joint_limits, hinges, feet, pops, joins, loops, weapons, jaw, tell, kinds, events, through]
FACE_CHECKS = [jaw, kinds, events]
NEEDS_EVENTS = {joins, weapons, tell, kinds, events}


def run(character, name):
    """Sample one clip and run every check that applies to it."""
    clip = character.sample(name)
    for check in FACE_CHECKS if clip.kind == "face" else BODY_CHECKS:
        if character.events_path or check not in NEEDS_EVENTS:
            check(clip)
    clip.apply_allow_list()
    clip.faults.sort(key=lambda fault: -fault["severity"])
    return clip
