"""Find the files that belong with a model: those beside it that are named after it."""
from pathlib import Path

from backend.events_file import is_readable

# For each kind, the names tried in order; {stem} is the model's file name without its ending.
NAMES = {
    "blend": ("{stem}.blend",),
    "events": ("{stem}_events.json", "{stem}.events.json", "{stem}.calls.json", "events.json"),
    "checker_config": ("{stem}_checker.json", "{stem}.checker.json"),
    "physics_config": ("{stem}_physics.json", "{stem}.physics.json"),
}


def beside(model: Path) -> dict[str, str | None]:
    """The full path of the first file there is of each kind, in the model's own folder; None where there is none.

    A file that cannot be read as events or calls is passed over, because nobody named it as the model's events.
    A Blender file goes only with a GLB: a model of another kind is brought in by Blender, which makes one.
    """
    found = {kind: first_there(model, kind) for kind in NAMES}
    return found if model.suffix.lower() == ".glb" else {**found, "blend": None}


def first_there(model: Path, kind: str) -> str | None:
    """The full path of the first file of a kind beside the model, or None."""
    paths = (model.with_name(name.replace("{stem}", model.stem)) for name in NAMES[kind])
    return next((str(path) for path in paths if path.is_file() and (kind != "events" or is_readable(path))), None)
