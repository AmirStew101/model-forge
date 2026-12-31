"""What a measurement needs to know: the physics config over its defaults, and the checker's config of the model."""
import json
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    # The share of the whole mass a bone carries, for example {"tail_01": 0.15}. A named bone stands for itself and
    # everything under it that is not named; the rest of the body keeps the measured proportions.
    "mass": {},
    # The meshes that weigh something; null: the checker config's body meshes, else every skinned mesh.
    "mass_meshes": None,
    # How dense the held props are beside the body; 0 leaves them out.
    "prop_density": 1.0,
    # Bones that can hold the character up, each with everything under it; null: the checker config's feet and hands.
    "contact_bones": None,
    # The height of the floor in metres; null: the checker config's.
    "floor": None,
    "gravity": 9.81,
    # Used only when the events file gives no frame rate; null: the checker config's, else 24.
    "fps": None,
    # How fast the game plays a clip, for example {"walk": 1.2}; a clip that is not named plays at 1.
    "speeds": {},
    # What the game adds to a clip, over what the events file says: {"walk": [{"frame", "left", "forward"}, ...]}
    # in metres since the start; [] adds nothing.
    "travel": {},
    "samples_per_frame": 2,
    # The acceleration at a sample is read from this many seconds of motion around it.
    "smooth_s": 0.2,
    "thresholds": {
        "contact_m": 0.01,          # a part this near the floor touches it
        "leave_m": 0.03,            # and still does until it is this high
        "still_mps": 0.3,           # a part slower than this is planted
        "leave_mps": 0.5,           # and still is until it is this fast
        "footprint_m": 0.02,        # points of a planted part this near the floor are its footprint
        # The underside of a foot that stands on the floor in the rest pose is up to this high there, and counts as
        # on the floor while it is no higher than that; null: 2.5 % of the model's height.
        "sole_m": None,
        "off_balance_m": 0.10,
        "off_balance_frames": 4,
        "unsupported_frames": 3,
        "flight_frames": 2,         # shorter gaps are not a flight
        "flight_deviation_m": 0.08,
    },
}
# What comes from a model's files and is not written in a physics config. props: [{name, group, bone, matrix, glb}],
# the library's props with the full path of each GLB; held: {clip: {start, changes}}, a clip's own `props` timeline;
# prop_weights: the JSON file that keeps what was measured on the props, or null.
FROM_FILES: dict[str, Any] = {"checker": None, "events": None, "props": [], "held": {}, "prop_weights": None}
# What the checker's loader and its travel read, for a model that has no checker config.
NO_CHECKER_CONFIG: dict[str, Any] = {
    "fps": 24,
    "arms": [],
    "legs": [],
    "jaw": {"face_bones": []},
    "face_prefix": "face_",
    "floor_y": 0.0,
    "feet": {"travel_mps": {}, "sliding_clips": []},
}


class PhysicsError(Exception):
    """A reason a clip cannot be measured, in one plain sentence."""


def read_config(
    checker_dir: str | Path,
    checker_config: str | Path | None = None,
    physics_config: str | Path | None = None,
    events: str | Path | None = None,
    props: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The whole config of a model from its files; only the checker's folder is required. Props are {props, held, prop_weights}."""
    given = read_object(physics_config, "physics config") if physics_config else {}
    return complete({
        **given,
        "checker_dir": str(checker_dir),
        "checker": read_object(checker_config, "checker config") if checker_config else None,
        "events": str(events) if events else None,
        **(props or {}),
    })


def complete(given: dict[str, Any]) -> dict[str, Any]:
    """A config with the defaults filled in; a misspelt name is refused rather than ignored."""
    refuse_unknown(given, {*DEFAULTS, *FROM_FILES, "checker_dir"}, "The physics config")
    thresholds = given.get("thresholds", {})
    refuse_unknown(thresholds, set(DEFAULTS["thresholds"]), "The physics config's thresholds")
    config = {**FROM_FILES, **DEFAULTS, **given}
    config["thresholds"] = {**DEFAULTS["thresholds"], **thresholds}
    checker = over_defaults(config["checker"] or {})
    config["checker"] = {**checker, "fps": config["fps"] or checker["fps"]}
    if config["samples_per_frame"] < 1:
        raise PhysicsError("samples_per_frame must be 1 or more.")
    if config["prop_density"] < 0:
        raise PhysicsError("prop_density must be 0 or more.")
    return config


def over_defaults(checker: dict[str, Any]) -> dict[str, Any]:
    """A checker config with what its loader needs filled in, because a config may leave out whole sections."""
    whole = {**NO_CHECKER_CONFIG, **checker}
    for name in ("jaw", "feet"):
        whole[name] = {**NO_CHECKER_CONFIG[name], **checker.get(name, {})}
    return whole


def refuse_unknown(given: Any, known: set[str], where: str) -> None:
    """Refuse a part of the config that is not an object or has a name nothing reads."""
    if not isinstance(given, dict):
        raise PhysicsError(f"{where} must be a JSON object.")
    unknown = sorted(name for name in given if name not in known and not name.startswith("_"))
    if unknown:
        raise PhysicsError(f"{where} has a name that is not known: {', '.join(unknown)}.")


def read_object(path: str | Path, what: str) -> dict[str, Any]:
    """Read a JSON file that must hold an object."""
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise PhysicsError(f"The {what} {path} cannot be read.") from error
    except ValueError as error:
        raise PhysicsError(f"The {what} {path} is not JSON.") from error
    if not isinstance(value, dict):
        raise PhysicsError(f"The {what} {path} must hold a JSON object.")
    return value
