"""Measure clips from the command line: python -m backend.physics model.glb --checker-dir DIR --out result.json"""
import argparse
import json
import sys
import time
from pathlib import Path

from backend.physics import PhysicsError, analyse, read_config


def read_arguments() -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(prog="backend.physics", description="Measure balance, contacts and flight.")
    parser.add_argument("glb")
    parser.add_argument("--checker-dir", required=True, help="the folder of the animation checker")
    parser.add_argument("--checker-config", help="the model's checker config")
    parser.add_argument("--physics-config", help="the model's physics config")
    parser.add_argument("--events", help="default: events.json beside the GLB")
    parser.add_argument("--props", help="a JSON file {props, held} with the model's props and when clips hold them")
    parser.add_argument("--fps", type=float, help="the frame rate, when the events file gives none")
    parser.add_argument("--clips", required=True, help="a JSON file with the list of clip names")
    parser.add_argument("--out", required=True, help="where to write {clips: {name: result}, failed: {name: reason}}")
    return parser.parse_args()


def main() -> int:
    """Measure every named clip; one that cannot be measured does not stop the others."""
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = read_arguments()
    done, failed = {}, {}
    try:
        config = read_config(
            arguments.checker_dir,
            arguments.checker_config,
            arguments.physics_config,
            arguments.events,
            json.loads(Path(arguments.props).read_text(encoding="utf-8")) if arguments.props else None,
        )
        config["fps"] = config["fps"] or arguments.fps
        for name in json.loads(Path(arguments.clips).read_text(encoding="utf-8")):
            started = time.perf_counter()
            try:
                done[name] = analyse(arguments.glb, name, config)
            except PhysicsError as error:
                failed[name] = str(error)
            print(f"{name}: {failed.get(name) or f'{time.perf_counter() - started:.2f} s'}", flush=True)
    except (PhysicsError, OSError, ValueError) as error:
        print(error)
        return 2
    if not done:
        print(next(iter(failed.values()), "No clip was named."))
        return 2
    Path(arguments.out).write_text(json.dumps({"clips": done, "failed": failed}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
