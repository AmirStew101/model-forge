# A note on a model

Work only inside this folder. This job's own folder is `$job`. Do the work now and finish it in this run: nobody can answer questions.

## The note

Written on the model itself, not on a clip.

$note
$replies
## The result wanted

Looking at the model, what the note asks for is plainly there, and it still looks like the same model. Everything the note does not name looks as it does now.

How to get there is yours to decide.

## What may change

$may_change

## What stays

$clips_line- The skeleton: the names, places and parents of its bones, unless the note is about it. A renamed or removed bone breaks the clips that move it.
- The textures, the materials and the UV maps, unless the note is about them.
- The names of the meshes, and every part being its own mesh.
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
- Work on the model from a script of your own in `$job\`, which the engine runs inside Blender with `bpy`:

```python
import sys
sys.path.insert(0, ".")
from engine.client import Engine
with Engine(blend=r"$job\work.blend", blender=r"$blender") as engine:
    print(engine.call("run_script", path=r"$job\my_script.py"))
    engine.call("save", blend=r"$job\out\model.blend")
```
$start_line
A script gives its answer in a variable called `RESULT`. The engine's other commands are the functions marked `@command` in `engine\actions.py`, `engine\export.py`, `engine\session.py` and `engine\view.py`.

## What to leave in `$job\out\`

- `model.blend`: your result, saved with the engine's `save`.
- `REPORT.md`: at most 30 lines. What you changed, the numbers before and after (triangles, sizes, whatever the note is about), how you looked at it, and anything of the note you could not do.

Look at pictures of the model, before and after, from the front, the side and behind, before you finish.
