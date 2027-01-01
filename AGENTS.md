# For an AI agent: set up Model Forge for your user

You are in the folder of a Windows desktop app. Your user has probably asked you to get it working for them. Do the steps below in order. Run every command from this folder. Every command prints what happened and ends by itself, except the one that starts the app. `--status`, `--stop`, `--restart` and `--set` act only on the copy in this folder: another copy of the app on this PC is not touched.

## What the app is

Model Forge shows, checks and edits game characters: a GLB with its animations. The user looks at clips, writes notes, retimes and poses by hand, or sends a note to an AI. It is a local web server in Python with a page shown in its own window. Blender runs hidden in the background to make edits.

## What it needs

| Needed | For | Who installs it |
|---|---|---|
| Windows 10 or 11 | everything | |
| Python 3.11 or newer | everything | the user, from python.org |
| Blender 5.3 | edits, audits, the self-test | the user, from blender.org |
| An AI program, signed in: Codex, Claude Code, the Antigravity CLI or the Gemini CLI | AI edits only; optional | the user |
| Internet | the first setup only | |

Node.js, git and administrator rights are not needed.

## Set it up

### 1. Python

```
python --version
```

If this is 3.11 or newer, go on. If `python` is not found or opens the Microsoft Store, try `py -3 --version` and use `py -3` in place of `python` below. If neither works, stop and ask the user to install Python from https://www.python.org/downloads/ with "Add python.exe to PATH" ticked, and to tell you when it is done.

### 2. Install and check

```
python run.py --setup --shortcut
```

This makes the folder `.venv`, installs the packages into it, makes a Desktop shortcut and prints a check. Leave out `--shortcut` if the user does not want one; the line `The Desktop shortcut to this copy is "..."` gives its name. When the Desktop already has a "Model Forge" shortcut that opens another copy, this copy gets one of its own, called "Model Forge (<folder name>)". Leave the other one alone: it may belong to whoever uses that copy. It takes a minute or two, and is safe to run again. Success is the line `Setup is done.`; it exits with 0. It also exits with 0 when Blender is missing, because the app can start without it.

The check has one line for each thing the app needs:

```
ok        Python: Python 3.13.5.
MISSING   Blender: Blender was not found on this PC. ...
            To fix it: Install Blender 5.3 or newer from blender.org, or choose where blender.exe is. ...
optional  Game folder: No game folder is set, so Send to game is off.
```

- `ok`: nothing to do.
- `MISSING`: fix it. The line under it says how.
- `optional`: a part of the app is off until it is there. Tell the user what it is for and let them choose.

Run the check by itself at any time. It exits with 0 when nothing is MISSING:

```
python run.py --check
python run.py --check --json
```

### 3. Fix what is missing

| Line | What to do |
|---|---|
| Python packages | Run step 2 again and read its output. Most often the PC is offline. |
| 3D view | Files are missing from this copy. Ask the user for a complete one. |
| Blender | If the user has it somewhere unusual, set it: `python run.py --set "blender=D:\Tools\Blender 5.3\blender.exe"`. Otherwise ask the user to install it, then check again. |
| Checker and audit scripts | The line says which copy is used. To go back to the ones that come with the app: `python run.py --set checker_dir= modeling_scripts_dir=`. If the app's own are gone, this copy of the app is not complete: ask the user for a complete one. |
| Library folder | The app's folder cannot be written in. Move it, for example to the user's Documents folder. |
| Port | Only shown as MISSING when you gave `--port` yourself, or no port is free. Leave `--port` out: the app then finds a free port by itself and keeps it. |
| AI edits | Optional. The line names the AI programs found and which is chosen. Under it, `Tell the user:` starts a sentence to pass on; see "Finished". For the choice see "AI edits" below. Only the user can install such a program and sign in to it. Do not ask for a password or a key: the app never needs one. |
| AI work folder | Optional. See "AI edits" below. |
| Game folder | Optional. Ask which game project models should be sent to, then: `python run.py --set "game_dir=D:\Projects\MyGame"` |
| Desktop shortcut | Optional: `python run.py --shortcut` |

### 4. Prove that it works

```
python run.py --selftest
```

This takes about a minute. It starts the app on a spare port with a temporary library, builds a sample character with Blender, adds a model from its GLB alone, and runs a check, an audit, a balance measurement, a retime and a pose on it, and sends a note to a stand-in for the AI, which uses no account. It prints `pass` or `FAIL` for each step and ends with `11 of 11 steps passed`, exit code 0. It needs Blender, and it does not touch the user's library. Do not add `--with-ai` unless the user agrees: it sends a note to the chosen AI, on their account.

### 5. Start it

```
python run.py --app
```

This opens the app's window and keeps running until the window is closed, so start it in the background. No port is needed: this copy uses the one it used last, or the next free one. If this copy is running already, the command brings its window to the front and ends with 0.

Confirm the start after about ten seconds:

```
python run.py --status
```

```
Running on port <port>: http://127.0.0.1:<port>
Windows connected: 1
Job: none
Log: ...
```

`Windows connected: 1` means that the window opened and works. It exits with 0 when the app is running and 1 when it is not. `--json` gives the same for a program.

Leave the app open for the user, or end it:

```
python run.py --stop
```

This finishes a running job first, waits, and prints `Model Forge has ended.` with exit code 0, also when the app was not running. The window closes by itself. If one stays on the screen, nothing is lost: it only has no app behind it any more. You cannot close it from here, so ask the user to.

How the app ends otherwise: started with `--app`, `Model Forge.exe` or the Desktop shortcut, it ends about 20 seconds after its window is closed. Started as plain `python run.py`, it runs until Ctrl+C.

On a first run the Setup panel opens by itself in the window. "Open the sample model" there adds a character to try everything on.

### Finished

Setup is finished when `--check` ends with `Ready.`, the self-test passed, and `--status` showed a connected window. Tell the user:

- how to start the app: `Model Forge.exe` in this folder, with the full path. Name a Desktop shortcut only if the check's line says that it opens this copy, and by the name given there;
- what is still `optional`, and what each of those would give them;
- every sentence after `Tell the user:` in the check, word for word. There is one for the chosen AI or, when none is chosen, for each AI program found. Always pass them on when they are there, whether or not the user has asked about AI: they say what a note to the AI sends, and to whom. When no AI program is found there is none, and nothing to say.

## Add the user's first model

One file is enough: the character's GLB, with its clips in it. In the window: "Add your model…" in the Setup panel. From a program, while the app is running, in PowerShell. Put the port that `--status` shows in place of `<port>`:

```
$model = @{name = "My character"; glb = "D:\art\hero.glb"} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:<port>/api/models -Method Post -ContentType "application/json" -Body $model
```

All paths are full paths. The app copies the GLB into its library and never changes the files it is given; only "Send to game" writes into the game's folder, and it first shows which files. `glb` may also be a `.blend`, `.fbx` or `.obj`: Blender then makes the GLB, the answer is a job, and the model appears when it is done. An open window shows a model added this way within a few seconds.

Do not write any JSON before you have added the model and seen what is there.

### What the app works out by itself

- **The list of clips.** A clip whose kind no events file gives is listed under a heading taken from the names.
- **Loops.** A clip loops when a word of its name says so (`idle`, `walk`, `run` and the like) and it ends where it starts. An events file that marks loops is followed instead.
- **Arms and legs**, by the bones' names, as Blender, Mixamo, Unreal, Unity and Rigify name them. The Parts tab lists them.
- **"Run checks"**, without a checker config. It looks for sudden jumps in every model and, on the legs it finds (a hip, knee, ankle and toe by name, with skin on the foot), for feet that slide or go under the floor. Knees that bend the wrong way are judged when the legs are bent a little in the rest pose. A walk on the spot is not counted as sliding, and a body off the floor is no fault. Arms and hands are not checked. An events file adds what needs only that, such as loop seams, events outside their clip and the warning before a hit.
- **The place in the game.** When the GLB is inside the game folder (`game_dir`), "Send to game" puts the model back there. A place saved in the app's Settings wins.
- **Props the events file places.** For every thing its `attachments` put on a bone, the file `<thing>.glb` is looked for (see the table under "Where the app looks") and shown on that bone.

### Files of your own

Keep them beside the GLB, named after it, and they are taken when the model is added:

| Field | File | Found beside `hero.glb` as | What it adds to the above |
|---|---|---|---|
| `glb` | the exported character, with its clips | | the one file needed: looking, comparing, notes, retime, pose, checks |
| `blend` | the Blender file the GLB was exported from | `hero.blend` | edits keep that file in step; without it one is made from the GLB |
| `events` | what happens in each clip, or the game's calls file | `hero_events.json`, `hero.events.json`, `hero.calls.json`, `events.json` | beats and hit windows on the timeline; an events file can also give clip kinds, props and loops |
| `checker_config` | the character's limits | `hero_checker.json`, `hero.checker.json` | its own limits in "Run checks", in place of the general ones |
| `physics_config` | settings for the balance view | `hero_physics.json`, `hero.physics.json` | a finer balance view |

`events.json` is taken whatever the model is called. A `.blend` is looked for only beside a GLB. A file found beside the GLB that cannot be read is left out; one you name gives its error. To see what would be taken, before adding:

```
Invoke-RestMethod http://127.0.0.1:<port>/api/beside -Body @{glb = "D:\art\hero.glb"}
```

In the request that adds a model, a field left out (or `null`) takes what is found beside, `""` means no file, and a full path takes that file.

To change a model's files later, send `PATCH http://127.0.0.1:<port>/api/models/<id>` with any of `blend`, `events`, `checker_config`, `physics_config`; `""` clears one. `GET http://127.0.0.1:<port>/api/models` lists the ids. Each version keeps its own copy of the events, so another events file counts from the next version brought in.

### Props

A prop is a GLB shown on a bone, such as a weapon in a hand. `GET http://127.0.0.1:<port>/api/models/<id>/props/found` lists what the app found: under `placed` every thing the events file places, with its file when one was found, and under `beside` other plain objects in the same folders, which nothing places. `POST .../props/from_events` with `{}` adds the placed things that were found and are not added yet; with `{"files": {"lantern": "D:\art\lantern.glb"}}` it adds one from a file you name. Either way only what is missing is made: a prop that is there keeps its place. A plain object is added with `POST .../props` and the bone that holds it. To have the app look in one more folder for this model: `PATCH .../models/<id>` with `{"props_folder": "D:\art\props"}`. In the window all of this is under "Manage props…".

### Faults

`GET http://127.0.0.1:<port>/api/models/<id>/versions/<n>/faults` gives what "Run checks" found, by clip: `clips` has the open faults, `ignored` those the user ignores, and `accepted` those the checker config allows. Each fault has an `id`, its `parts`, `value`, `range` (the lowest and highest allowed) and `frames`. These take `{"clip": "<clip>", "fault": "<id>"}`:

- `POST .../faults/ignore` and `POST .../faults/unignore`. An ignored fault is kept for the model, in every version, until a check of the current version no longer finds it. Ignore one only when the user says so.
- `POST .../faults/fix`, for a fault whose `fix` is not null. It starts a job that works out a change without an AI, tries it out and changes nothing. The job's `result` has the change in words as `lines`, and as `edit`, or else `reason`, why none is sure. To make it, send `{"version": <n>, "clip": "<clip>", ...edit}` to `POST /api/models/<id>/edits`; the result waits for Accept or Reject like any other.

### Write a checker config

Worth it when the general checks are not enough: the arms and hands are to be checked, the joints have limits of their own, a walk on the spot has a known speed, a floating body should be a fault, limbs must not pass into the body, or the character has guns or a jaw. The format is in `tools/checker/README.md`, and `samples/sample_checker.json` is a whole example.

1. Get the GLB's node names, because the config names bones exactly as the GLB does. After the setup:
   ```
   .venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'tools/checker'); import glbread; print('\n'.join(glbread.Glb(sys.argv[1]).names))" "D:\art\hero.glb"
   ```
2. Start with `{}`, which is valid, and add `legs` first: the foot, floor and knee checks need it. Your config takes the place of the app's own, so legs that it leaves out are no longer checked.
3. Add `arms`, `joint_limits` for the joints that matter, `feet.travel_mps` for clips that walk on the spot, and `tell` if the character attacks. Leave out what the character does not have.
4. Try it without the app:
   ```
   .venv\Scripts\python.exe tools\checker\check_anims.py "D:\art\hero.glb" --config "D:\art\hero_checker.json" --events "D:\art\hero_events.json" --jobs 1
   ```
   Leave out `--events` when there is no events file; a calls file does not work here. Exit code 0: no faults. 1: it found faults, which are listed. 2: the config or a file is wrong, and the last line says what.
5. Save the config beside the model's own files, not in this folder, as `hero_checker.json`. For a model that is added already, give its path with `PATCH`.

### Write an events file

Worth it when the timeline should show beats and hit windows, a clip moves only a part of the body, something is held, or a loop is not seen as one. A game that already lists the moments in each clip for its import script has a calls file: the app takes it as it is, so do not rewrite it. The app reads a calls file and never writes one: after a retime, "Send to game" says that the events stay behind, and the moments have to be moved in the game's own file.

The format of both is under "The events file" in `tools/checker/README.md`; `samples/sample_events.json` is an example of an events file. Only what is known has to be in it, but give every clip an entry (`{"events": []}` will do): "Run checks" reports a clip that an events file leaves out. Do not invent hit frames: ask the user.

### Write a physics config

The balance view works without one. `{}` is valid. Every name it can hold, with its meaning, is in `DEFAULTS` at the top of `backend/physics/config.py`.

## Where the app looks, and how to change it

Every default is a general place: beside the file that was chosen, inside the app's own folder, or where programs are usually installed. No default is a folder of one person's PC, and nothing in the app works only because of where its user keeps things. A place the user gives wins over the default, and for a setting an empty value goes back to it. Two things work a little differently: a model's own files are looked for once, when it is added, so clearing one later means the model has none; and a props folder is looked in as well as the two default places, after them. When the default place does not have the thing, say so and ask the user for the place; do not go looking through their folders.

| What | Where the app looks by default | How the user gives another place |
|---|---|---|
| Blender | where it is usually installed, and on the PATH | the setting `blender` |
| The animation checker and the modeling scripts | `tools\checker` and `tools\modeling` in the app's folder | the settings `checker_dir` and `modeling_scripts_dir`. A folder without the tool in it is passed over, and a model without a checker config of its own is always checked by the app's own copy |
| A model's Blender file, events, checker config and physics config | beside the model's file, named after it | a field when adding the model, or `PATCH` later |
| A model's props | the model's folder, then the folder of its events file | `props_folder` of the model, or a file named for one thing |
| A model's place in the game | the file it came from, when that lies inside the game folder | "GLB goes to" in Settings, which is `game` in `PATCH` |
| The game folder | none | the setting `game_dir` |
| The library and the logs | `workspace\` and `logs\` in the app's folder | moving the app's folder |
| The folder the AI works in | `workspace\ai` in the app's folder | the setting `ai_workspace_root` |
| An AI program | found on the PATH and where it is usually installed | the setting `ai.<name>.program` |
| The port | a free one, kept from then on | `--port` |

## Settings

```
python run.py --settings
python run.py --set name=value "other name=value with spaces"
```

An empty value goes back to the default. These also work while the app is running.

| Name | What it is |
|---|---|
| `blender` | Blender's program file. Found by itself when not set. |
| `game_dir` | The game project that "Send to game" copies models into. A model whose GLB is inside it needs no other setting for that. |
| `ai_provider` | The AI that works on notes: `codex`, `claude`, `antigravity`, `gemini`, `custom`, or empty for none. |
| `ai.codex.program`, `ai.codex.model`, `ai.codex.effort` | Codex's program, model and effort. Found by itself, and its own choices, when not set. |
| `ai.claude.program`, `ai.claude.model`, `ai.claude.effort` | The same for Claude Code. |
| `ai.antigravity.program`, `ai.antigravity.model` | The same for Antigravity. A model's name carries its effort. |
| `ai.gemini.program`, `ai.gemini.model` | The same for the Gemini CLI, which has no effort. |
| `ai.gemini.trust_folder` | `on` or `off`: let the Gemini CLI trust the AI work folder, which it needs to work there. Off by default; the user decides. |
| `ai.custom.command`, `ai.custom.model` | The user's own command line, and what stands for `{model}` in it. |
| `ai_workspace_root` | The folder the AI works in. |
| `hide_user_name` | `on` or `off`: keep the user's Windows name from the AI. On by default. |
| `open_maximized` | `on` or `off`: open the app's window filling the screen. On by default. |
| `checker_dir`, `modeling_scripts_dir` | Other copies of the tools in `tools/`, used in place of the app's own. Rarely changed. A model without a checker config of its own is always checked by the app's own copy. |

## AI edits, and what leaves the PC

AI edits are off until the user chooses an AI. It has to be an agent program that can run commands and write files in a folder. `python run.py --check` lists the ones found and whether they are signed in. Ask the user which they want, then:

```
python run.py --set ai_provider=codex
```

| `ai_provider` | Program | To get it | Kept inside the AI work folder? |
|---|---|---|---|
| `codex` | the Codex app, with GPT | the user installs it from the Microsoft Store and signs in | Yes: it runs in its own sandbox. |
| `claude` | Claude Code | the user installs it, then runs `claude auth login` | Told to: it gets rules, but nothing on the PC enforces what a script it runs writes. |
| `antigravity` | Google's Antigravity CLI, for a Google account | the user installs it from antigravity.google and signs in | Told to, in the same way. |
| `gemini` | Google's Gemini CLI, for a Gemini API key | the user installs it and gives it the key | Told to, in the same way. |
| `custom` | any other | see below | No, unless the command limits itself. |

Tell the user the last column for the one they choose. Google has two: the Gemini CLI takes no personal Google account since June 2026, so someone with only a Google account wants Antigravity.

A program that is installed is finished inside the app, by the user: Settings, on the AI tab, has a Sign in button for the chosen program, which opens that program's own sign-in. The Gemini CLI also works only in a folder it trusts. The switch "Trust the AI work folder" on the same tab lets it, in Model Forge's jobs only; Gemini then loads any settings files it finds in that folder. Ask the user before you turn it on for them with `python run.py --set ai.gemini.trust_folder=on`.

If a job fails with any of them, show the user the message and do not switch off that program's own safety checks to get past it.

**A custom command** is the command line of any agent program. `{brief}` stands for the file that says what to do, `{folder}` for the job's folder and `{model}` for `ai.custom.model`. It runs in the AI work folder, with the brief also on its standard input, and is done when it ends. It must leave `out\model.blend` and `out\REPORT.md` in the job's folder, as the brief says. In PowerShell:

```
python run.py --set ai_provider=custom "ai.custom.command=D:\Tools\agent.exe --task {brief}"
```

Quote a path with spaces inside the command. `backend/standin_ai.py` is a small working example.

Sending a note to the AI gives a copy of the model, the note, and the model's limits and events to the company behind that AI, through the user's own account with it. The program also adds the user's own instruction files and settings for it. Nothing else in the app sends anything. After choosing an AI, run `--check` again and give the user its `Tell the user:` sentence before the first note is sent.

With `hide_user_name` on, the app does not give the AI a file or a folder that shows the user's Windows name. If this app's folder is inside `C:\Users\<name>`, the AI work folder starts out breaking that rule, and the check says so. Ask the user which they want:

- keep the rule and use a folder elsewhere: `python run.py --set "ai_workspace_root=C:\ModelForgeAI"`
- turn the rule off: `python run.py --set hide_user_name=off`

## The user's data

Models, notes and settings are in `workspace/`, logs in `logs/`. Never delete `workspace/`, commit it, or copy it anywhere without being asked.

To give the app to someone else: `python run.py --pack` writes `dist\ModelForge-<version>.zip` without the user's data. It refuses, naming the files, when one of them shows the user's name or holds a key.

## Updating the app

1. Replace every file and folder with the new ones, but keep `workspace/`. `.venv/` and `logs/` can stay.
2. If `requirements.txt` changed, run `python run.py --stop`, then `python run.py --setup`, then start the app as in step 5 above, and go on with 4.
3. Otherwise:
   ```
   python run.py --restart
   ```
   This finishes a running job first, starts the app again on the same port, and prints `Model Forge has started again, on port <port>.` The open window connects again by itself. If the app was not running, it says so and there is nothing to do. If it says that the running app is too old to restart itself, ask the user to close its window and open the app again.
4. `python run.py --check`

## When something fails

1. `python run.py --check` first.
2. The app does not start: read the last lines of the newest `logs\app_*.log`, or run `python run.py --no-window` and read the console.
3. A job failed: the window shows the reason in a sentence. The program's own output is in `logs/`, named after the job.
4. The self-test failed: the step's line says why, and the steps after it were not run.
5. `--status` shows no connected window: open the address it prints in a browser. If that works, only the window failed to open.

Do not change files in `backend/`, `engine/`, `web/` or `tools/` to get past a failure. Say what failed and show the user the message.
