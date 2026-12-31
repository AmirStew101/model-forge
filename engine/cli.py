"""Run one engine command from the command line and print its result as JSON.

    python engine/cli.py [--blender EXE] [--blend FILE] <cmd> [json args]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.client import Engine, EngineError  # noqa: E402


def main() -> int:
    """Start an engine, run the command and return the exit code: 0 when it worked, 1 when it failed."""
    parser = argparse.ArgumentParser(description="Run one engine command.")
    parser.add_argument("--blender", help="Blender's program file; found when it is not given")
    parser.add_argument("--blend", help="Blender file to open first")
    parser.add_argument("cmd", help="command name, for example actions")
    parser.add_argument("args", nargs="?", default="{}", help="arguments as a JSON object, or - to read them from stdin")
    options = parser.parse_args()
    text = sys.stdin.read() if options.args == "-" else options.args
    try:
        args = json.loads(text)
    except ValueError as error:
        parser.error(f"the arguments are not JSON: {error}")
    if not isinstance(args, dict):
        parser.error("the arguments must be a JSON object")
    try:
        with Engine(blend=options.blend, blender=options.blender) as engine:
            print(json.dumps(engine.call(options.cmd, **args), indent=2))
    except EngineError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
