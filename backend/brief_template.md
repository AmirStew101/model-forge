# A note on one animation

Work only inside this folder. This job's own folder is `$job`. Do the work now and finish it in this run: nobody can answer questions.

## The note

Written on the clip `$clip`, $where.

$note
$replies
## The result wanted

When `$clip` plays, what the note asks for is plainly there, $where_result. It still reads as one natural movement. Everything the note does not name looks as it does now.

How to get there is yours to decide.

## What may change

$may_change

## What stays

- Every other clip, key for key. The app compares them afterwards and puts back any that changed.
- This clip's first and last pose, its length (frame 0 to $last_frame at $fps frames a second) and its events, unless the note is about them.
$limits_line- The skeleton, the meshes, the materials and the names of everything.
- Anything the note does not name.

## Files to read

- `$job\work.blend`: the current version, to work from. Do not change this file; save your work under `$job\out\`.
- `$job\before.glb`: the current version as it is delivered, to compare with.
$ref_lines
## Commands

Run these from this folder, in PowerShell. Run one Blender at a time.
$rules_line
- Python: `$python`
- Blender: `$blender`
- One engine command, for example the list of actions:
  `$run_python engine\cli.py --blend $job\work.blend actions`
  The JSON arguments go last; `-` reads them from standard input, which avoids quoting trouble.
- Several edits in one session, from a script of your own in `$job\`, run with the same Python from this folder:

```python
import sys
sys.path.insert(0, ".")
from engine.client import Engine
with Engine(blend=r"$job\work.blend", blender=r"$blender") as engine:
    print(engine.call("actions"))
```

The engine's commands, with their arguments, are the functions marked `@command` in `engine\actions.py`, `engine\export.py`, `engine\session.py` and `engine\view.py`. `render` writes a picture of one frame, `pose_sample` gives the numbers of a pose, and `run_script` runs a Python file inside Blender.
$checker_line
## What to leave in `$job\out\`

- `model.blend`: your result, saved with the engine's `save`.
- `model.glb`: your result, exported with the engine's `export_glb`, for the clip `$clip` at least.
$entry_line- `REPORT.md`: at most 30 lines. What you changed, the numbers before and after, how you looked at it, and anything of the note you could not do.

Look at the clip, before and after, on the frames the note is about, before you finish.
