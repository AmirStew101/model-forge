"""Measure one clip: centre of mass, contacts, support, flight and findings."""
from pathlib import Path
from typing import Any

import numpy as np

from backend.physics.balance import centre_of_mass, margin, support_polygons
from backend.physics.body import Body, checker_modules, load_body
from backend.physics.config import PhysicsError, complete
from backend.physics.contacts import Contact, follow_part, hold
from backend.physics.findings import Span, off_balance, off_the_arc, on_the_ground, runs, tidy, unsupported
from backend.physics.flight import measure_flight
from backend.physics.held import add_props, changes_of, held_props
from backend.physics.motion import looped, motion, pressure_points
from backend.physics.travel import Travel, find_travel


def analyse(glb_path: str | Path, clip_name: str, config: dict[str, Any]) -> dict[str, Any]:
    """Measure a clip and return the result that the balance view reads.

    The config needs "checker_dir"; read_config makes a whole one from a model's files.
    """
    config = complete(config)
    body = load_body(glb_path, config)
    if clip_name not in body.character.glb.animations:
        raise PhysicsError(f"{Path(glb_path).name} has no clip called {clip_name}.")
    if body.character.kind(clip_name) == "face":
        raise PhysicsError(f"{clip_name} is a face clip. It does not move the body.")
    frames = sample_frames(body.character.length(clip_name), config["samples_per_frame"])
    world = body.character.pose(clip_name, frames)[2]
    return measure(body, config, clip_name, frames, world)


def sample_frames(end: float, per_frame: float) -> np.ndarray:
    """Evenly spaced frames from 0, always with the last one."""
    grid = np.arange(0, end + 1e-3, 1 / per_frame)
    return grid if end - grid[-1] < 1e-3 else np.append(grid, end)


def measure(body: Body, config: dict[str, Any], clip: str, frames: np.ndarray, world: np.ndarray) -> dict[str, Any]:
    """Every measurement of a posed clip, in the result's shape."""
    limits, fps = config["thresholds"], body.character.fps
    speed = clip_speed(body, config, clip)
    seconds = frames / fps / speed
    travel = find_travel(body, config, clip, frames)
    glbread = checker_modules(config["checker_dir"])["glbread"]
    contacts = {name: follow_part(part, world, travel.offset, seconds, body.floor, limits, glbread)
                for name, part in body.contacts.items()}
    props, unweighed = held_props(body, config, clip, frames, world)
    alone = centre_of_mass(world, body.masses)
    com = add_props(alone, props)
    for path in (alone, com):
        path[:, [0, 2]] += travel.offset
    grounded, parts, clearance = lying(body, world, contacts, limits)
    aloft = ~grounded & ~np.any([contact.touching for contact in contacts.values()], axis=0)
    flying, hovering, grounded = sort_spans(frames, aloft, grounded, clearance, limits)
    support = support_polygons(contacts, len(frames))
    margins, away = margins_of(com[:, [0, 2]], support, grounded)
    swapped = changes_of(props, len(frames))
    speeds, accelerations = move(body, clip, com, seconds, starts_anew(aloft, swapped), config["smooth_s"])
    pressure = pressure_points(com, accelerations, body.floor, config["gravity"])
    dynamic, _ = margins_of(pressure, support, grounded)
    pressure[np.isnan(dynamic)] = np.nan
    # What is let go of in the air no longer moves with the body, so such a flight is the body's alone.
    flights = [measure_flight(alone if swapped[first + 1:last + 1].any() else com, seconds, first, last, config["gravity"])
               for first, last in flying]
    findings = [
        *off_balance(frames, margins, dynamic, away, np.hypot(speeds[:, 0], speeds[:, 2]), limits),
        *unsupported(frames, hovering, clearance, limits),
        *off_the_arc(frames, flights, limits, travel.approximate),
        *on_the_ground(frames, runs(grounded), parts),
    ]
    return {
        "ran": True,
        "fps": fps,
        "limits": {"off_balance": limits["off_balance_m"]},
        "speed": speed,
        "floor": body.floor,
        "travel_added": travel.source is not None,
        "travel": describe_travel(travel),
        "mass": {
            "method": body.masses.method,
            "regions": body.masses.regions,
            "props": [{"name": prop.name, "share": round(prop.share, 4), "frames": in_frames(frames, runs(prop.held))}
                      for prop in props],
            "props_not_weighed": unweighed,
        },
        "frames": [tidy(frame) for frame in frames],
        "com": rounded(com),
        "support": [None if polygon is None or grounded[i] else rounded(polygon) for i, polygon in enumerate(support)],
        "margin": or_null(margins),
        "pressure_point": [None if np.isnan(point[0]) else np.round(point, 3).tolist() for point in pressure],
        "dynamic_margin": or_null(dynamic),
        "contacts": {name: in_frames(frames, runs(contact.planted)) for name, contact in contacts.items()},
        "on_ground": in_frames(frames, runs(grounded)),
        "flight": [{
            "start": tidy(frames[flight.first]),
            "end": tidy(frames[flight.last]),
            "deviation": round(flight.deviation, 4),
            "peak": round(flight.peak, 4),
        } for flight in flights],
        "findings": sorted(findings, key=lambda found: found["frames"][0]),
    }


def sort_spans(
    frames: np.ndarray,
    aloft: np.ndarray,
    grounded: np.ndarray,
    clearance: np.ndarray,
    limits: dict[str, float],
) -> tuple[list[Span], list[Span], np.ndarray]:
    """Tell the spans with nothing on the floor apart: flights, hovering just above it, and a roll's small gaps.

    Returns the flights, the hovering spans, and where the body lies on the floor with those gaps closed.
    """
    flying, hovering, lies = [], [], grounded.copy()
    for first, last in runs(aloft):
        if clearance[first:last + 1].max() > limits["leave_m"]:
            if frames[last] - frames[first] >= limits["flight_frames"] - 1e-6:
                flying.append((first, last))
        elif touches_ground(grounded, (first, last)):
            lies[first:last + 1] = True
        else:
            hovering.append((first, last))
    return flying, hovering, lies


def clip_speed(body: Body, config: dict[str, Any], clip: str) -> float:
    """How fast the game plays a clip: the physics config's number, else the events file's, else 1."""
    speed = config["speeds"].get(clip, body.character.info(clip).get("playback_speed", 1))
    if not isinstance(speed, (int, float)) or speed <= 0:
        raise PhysicsError(f"The playback speed of {clip} must be more than 0.")
    return float(speed)


def lying(
    body: Body,
    world: np.ndarray,
    contacts: dict[str, Contact],
    limits: dict[str, float],
) -> tuple[np.ndarray, list[str], np.ndarray]:
    """Where the trunk, head or limbs touch the floor, the bone that does, and the lowest point but for the tail."""
    lowest = np.min([contact.height for contact in contacts.values()], axis=0)
    if body.trunk is None:
        return np.zeros(len(world), bool), [""] * len(world), lowest
    height, bones = body.trunk.lowest(world)
    height = height - body.floor
    grounded = hold(height < limits["contact_m"], height < limits["leave_m"])
    names = [body.character.glb.names[bone] if down else "" for bone, down in zip(bones, grounded)]
    return grounded, names, np.minimum(lowest, height)


def touches_ground(grounded: np.ndarray, span: Span) -> bool:
    """Whether the body lies on the floor just before or after a span."""
    first, last = span
    return bool((first > 0 and grounded[first - 1]) or (last + 1 < len(grounded) and grounded[last + 1]))


def margins_of(points: np.ndarray, support: list[np.ndarray | None], grounded: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The margin of a floor point and its way out of the polygon at every sample; not a number where unknown."""
    margins, away = np.full(len(points), np.nan), np.zeros((len(points), 2))
    for i, polygon in enumerate(support):
        if polygon is not None and not grounded[i] and not np.isnan(points[i]).any():
            margins[i], away[i] = margin(points[i], polygon)
    return margins, away


def starts_anew(aloft: np.ndarray, swapped: np.ndarray) -> np.ndarray:
    """The samples where the motion breaks: at a take-off, a landing, and when a prop comes or goes."""
    breaks = swapped.copy()
    breaks[1:] |= aloft[1:] != aloft[:-1]
    return breaks


def move(
    body: Body,
    clip: str,
    com: np.ndarray,
    seconds: np.ndarray,
    breaks: np.ndarray,
    window: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Speed and acceleration of the centre of mass, over the join when the events say the clip loops."""
    loops = body.character.info(clip).get("loop") and len(com) > 2 and not breaks.any()
    return (looped if loops else motion)(com, seconds, breaks, window)


def or_null(values: np.ndarray) -> list[float | None]:
    """Metres to a tenth of a millimetre, null where there is no number."""
    return [None if np.isnan(value) else round(float(value), 4) for value in values]


def describe_travel(travel: Travel) -> dict[str, Any] | None:
    """Where the travel was read and what was added at every sample; None when nothing was.

    A page that shows the clip in place takes the offset off the other places again.
    """
    if travel.source is None:
        return None
    return {"from": travel.source, "approximate": travel.approximate, "offset": rounded(travel.offset)}


def in_frames(frames: np.ndarray, spans: list[Span]) -> list[list[float]]:
    """Spans of samples as pairs of frames."""
    return [[tidy(frames[first]), tidy(frames[last])] for first, last in spans]


def rounded(points: np.ndarray) -> list[list[float]]:
    """Points to the millimetre."""
    return np.round(points, 3).tolist()
