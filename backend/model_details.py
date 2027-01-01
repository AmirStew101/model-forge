"""Check what is kept on a model's record besides its files: its budgets, and where it goes in the game."""
from pathlib import Path
from typing import Any

from backend.common import ForgeError

BUDGETS = ("triangles", "texture", "influences")
GAME_KEYS = ("glb_to", "events_to", "then_run", "run_in")


def check_budgets(budgets: dict[str, Any]) -> dict[str, int]:
    """Return the budgets that are set: whole numbers above 0."""
    for name, value in budgets.items():
        if name not in BUDGETS:
            raise ForgeError(f"There is no budget called {name}.")
        if value is not None and (type(value) is not int or value < 1):
            raise ForgeError(f"The budget for {name} must be a whole number above 0.")
    return {name: value for name, value in budgets.items() if value is not None}


def check_poses(poses: dict[str, Any]) -> dict[str, dict[str, list[float]]] | None:
    """Return the audit's test poses: for each name, bones with their turn in degrees around x, y and z."""
    for name, bones in poses.items():
        if not isinstance(bones, dict) or not bones:
            raise ForgeError(f"The test pose {name} must name at least one bone.")
        for bone, turn in bones.items():
            if not isinstance(turn, list) or len(turn) != 3 or not all(type(value) in (int, float) for value in turn):
                raise ForgeError(f"In the test pose {name}, {bone} must have three numbers of degrees.")
    return poses or None


def inside_game(text: str, game_dir: str, what: str) -> Path:
    """A path inside the game folder, given in full or from that folder; any other is refused."""
    if not game_dir:
        raise ForgeError("No game folder is set. Choose it in the settings first.", 409)
    root = Path(game_dir).resolve()
    path = (root / text.strip().strip('"')).resolve()
    if path == root or not path.is_relative_to(root):
        raise ForgeError(f"The {what} must be inside the game folder, {root}.")
    return path


def place_in_game(record: dict[str, Any], game_dir: str) -> dict[str, str] | None:
    """Where a model goes in the game: what was saved for it, or else its source GLB when that is in the game folder.

    Nothing is worked out from a game folder that is not there.
    """
    if record.get("game"):
        return record["game"]
    source = Path(record["source"]["glb"])
    if not game_dir or not Path(game_dir).is_dir() or source.suffix.lower() != ".glb":
        return None
    return {"glb_to": str(source)} if source.resolve().is_relative_to(Path(game_dir).resolve()) else None


def check_game(game: dict[str, Any] | None, game_dir: str) -> dict[str, str] | None:
    """Return where the model goes in the game, with full paths; None or no target clears it."""
    if not game or not (game.get("glb_to") or "").strip():
        return None
    unknown = [name for name in game if name not in GAME_KEYS]
    if unknown:
        raise ForgeError(f"Send to game has no setting called {', '.join(unknown)}.")
    if not all(value is None or isinstance(value, str) for value in game.values()):
        raise ForgeError("The settings of Send to game must be text.")
    given = {name: value.strip() for name, value in game.items() if value and value.strip()}
    for name, suffix, what in (("glb_to", ".glb", "GLB's target"), ("events_to", ".json", "events file's target")):
        if name in given:
            path = inside_game(given[name], game_dir, what)
            if path.suffix.lower() != suffix:
                raise ForgeError(f"The {what} must be a {suffix} file.")
            given[name] = str(path)
    if "run_in" in given:
        folder = Path(game_dir).resolve()
        if Path(given["run_in"]) != folder:
            folder = inside_game(given["run_in"], game_dir, "command's folder")
        if not folder.is_dir():
            raise ForgeError(f"There is no folder {folder}.")
        given["run_in"] = str(folder)
    return given
