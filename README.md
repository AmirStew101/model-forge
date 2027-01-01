# Model Forge

A desktop app for looking at, checking and editing game characters and their animations. Open a model (GLB), play its clips, compare versions, write notes on a clip, retime and pose by hand, run checks, see where and how a fault is at fault, ignore it or have the app fix it where it can, and let an AI do a note. Edits are made with Blender in the background, one clip at a time, and nothing else in the file changes. It runs only on your PC.

## What it needs

| | |
|---|---|
| **Windows** | 10 or 11 |
| **Python** | 3.11 or newer, from [python.org](https://www.python.org/downloads/) |
| **Blender** | 5.3, from [blender.org](https://www.blender.org/download/). Only this version is tested: the check marks an older one as missing, and a newer one may work. Without Blender you can look, compare and write notes, but not edit or audit. |
| **An AI program** (optional) | For AI edits: Codex, Claude Code, the Antigravity CLI or the Gemini CLI, signed in with your own account, or any agent program you give a command for. Everything else works without one. |

The first setup needs the internet, to fetch a few Python packages.

## Set it up

**With an AI agent:** ask it to set up the app in this folder. It will find what it needs in `AGENTS.md`.

**By yourself:**

1. Put this folder somewhere you can write in, such as your Documents folder.
2. Double-click `Model Forge.exe`. The first time it sets itself up in a console window, which takes a minute or two, and then opens.
3. The Setup panel shows what is there and what is missing, with a button or a sentence for each. "Open the sample model" gives you something to try everything on.

Windows may warn about `Model Forge.exe`, because it is not signed. `Model Forge.bat` does the same, and so does the console:

```
python run.py --setup --shortcut
python run.py
```

## Start it

Double-click the **Model Forge** shortcut on the Desktop, or `Model Forge.exe` in this folder. A second double-click brings the open window to the front.

**To end it,** close the window: started this way, the app ends about 20 seconds later, after finishing a job that is still running. Started as plain `python run.py`, it goes on without a window until Ctrl+C. `python run.py --stop` ends it either way.

Two copies of the app, in two folders, can run at the same time. Each has its own library and its own port.

## Add your model

Press **Add your model…** in the Setup panel, or choose **Add model…** at the end of the model picker, and pick one file: your character's GLB. An FBX, OBJ or Blender file works too, when Blender is installed. No AI and no other file is needed. The app then:

- lists the clips under headings taken from their names;
- takes a clip as a loop when its name says so and it ends where it starts;
- finds arms and legs by the bones' names;
- can **Run checks** with general limits: sudden jumps everywhere, and the feet and knees of the legs it finds. Arms and hands are checked only with limits of your own;
- when the GLB is in your game's folder, knows that **Send to game** puts it back there.
- shows the props its events file places, such as a hammer in the hand, when `hammer.glb` is beside the model. Other objects beside it are offered under **Manage props…**.

A file of your own adds more, and is picked up when you keep it beside the model with its name. For `hero.glb`: `hero.blend` (the file it is made in), `hero_events.json` or your game's `hero.calls.json` (when things happen in each clip), `hero_checker.json` (the character's own limits) and `hero_physics.json` (for the balance view). All but the Blender file are JSON; `AGENTS.md` and `tools/checker/README.md` say how they are written.

Wherever the app looks for something by itself, it looks in a general place: beside the file you chose, in its own folder, or where programs are usually installed. A place you give in Settings, or in the window that asks, is used instead, and clearing a setting goes back to the app's own. Help's page "Where the app looks" lists each one.

## From the console

```
python run.py                    start in its own window; runs in the console until Ctrl+C
python run.py --app              start as the desktop app does: ends when its window is closed
python run.py --status           show whether it is running, its port, windows and job (--json for a program)
python run.py --stop             end it, after a job that is still running
python run.py --setup            install what the app needs into .venv, then show the check
python run.py --shortcut         make the Desktop shortcut
python run.py --check            show what the app needs and what of it is there (--json for a program)
python run.py --settings         show the settings (--json for a program)
python run.py --set name=value   change settings; an empty value goes back to the default
python run.py --restart          start it again, after its files were replaced
python run.py --selftest         prove that everything works, on a temporary library
python run.py --pack             write a copy to give away, in dist
python run.py --version          show the app's version
python run.py --no-window        start only the server
python run.py --port N           use this port; without it, the one it used last or the next free one
```

## Which AI

No AI is chosen at first. Pick one in Settings, on the AI tab, or with `python run.py --set ai_provider=codex` (or `claude`, `antigravity`, `gemini`, `custom`). It has to be an agent program: one that can run commands and write files in a folder, not only chat.

| AI | Signs in with | Kept inside its work folder? | Tried on Windows? |
|---|---|---|---|
| Codex (GPT) | your OpenAI account | Yes: it runs in its own sandbox | Yes |
| Claude Code | your Claude account | Told to: it gets rules, but nothing on the PC enforces what a script it runs writes | Yes |
| Antigravity | your Google account | Told to, in the same way | Yes |
| Gemini CLI | a Gemini API key | Told to, in the same way | Yes |
| Custom command | whatever your command uses | No, unless your command limits itself | Yes, with a stand-in program |

Google has two. The Antigravity CLI signs in with a Google account and uses that account's plan. The Gemini CLI takes a Gemini API key: since June 2026 it takes no personal Google account.

A program that is on your PC is set up inside the app. Settings, on the AI tab, has a Sign in button for the one you choose, and for the Gemini CLI the switch that lets it trust the AI work folder.

Whatever the AI does, the app takes only what the note is about from its result, puts back the rest, and keeps nothing until you accept it.

## Your data

- `workspace/` holds your models, notes and settings. `logs/` holds the output of the programs the app runs. Neither is part of a packed copy, and git leaves both out.
- The app only answers on this PC. Nothing is sent anywhere, except when you send a note to the AI: the model, the note, and its limits and events then go to the AI you chose, through your own account with it.
- **To update the app,** end it, replace everything except `workspace/` and run `python run.py --setup` again. When `requirements.txt` is the same, `python run.py --restart` is enough.

## When something does not work

1. Run `python run.py --check`: it says what is missing and how to fix it.
2. Look in `logs/`: `app_<date>.log` for the app, and one file for each job.

## What is in this folder

- `backend/`: the server, its library of models and its background jobs
- `web/`: the page in the window
- `engine/`: what runs inside Blender
- `tools/`: the animation checker and the mesh audit; `tools/checker/README.md` has the format of a character's limits
- `samples/`: the sample character and the script that makes it
- `launcher/`: the source of `Model Forge.exe`, its icon and the scripts that build it

Model Forge is under the MIT licence: see `LICENSE`. The 3D view uses [three.js](https://threejs.org), whose licence is in `web/vendor/three/LICENSE`.
