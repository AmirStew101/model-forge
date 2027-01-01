# Animation checker

Measures every clip in a character's GLB and lists the faults with numbers. Needs Python with numpy. The app's **Run checks** runs it.

```
python check_anims.py <glb> --config <character>.json [--events events.json] [--clips a,b]
                      [--jobs 2] [--json out.json] [--compare older.glb]
```

`events.json` beside the GLB is used by default. Exit code 0: every clip passes. 1: a fault. 2: it cannot run.

## What it checks, and what each check needs

| Check | Looks for | Needs in the config |
|---|---|---|
| `limit` | joints past their limits | `arms` (elbows, wrists, fingers), `joint_limits` (any other joint) |
| `hinge` | knees bending the wrong way or away from the foot | `legs` |
| `floor` | skin or bones under the floor, a body that floats | `legs` |
| `slide` | planted feet that creep or drag | `legs`; `feet.travel_mps` for clips animated in place |
| `pop` | a bone that jumps within one frame | nothing |
| `join`, `loop` | clips that do not start and end where their neighbours do | the events file's `from_clip`, `to_clip`, `loop` |
| `aim`, `roll` | guns off their target or tilted on a shot | `weapons` |
| `jaw` | a jaw past its limit or not shut | `jaw` |
| `tell` | attacks with too little warning | the events file's hit windows; `tell` |
| `kind` | clips that key bones outside their kind | the events file's `bone_sets` and each clip's `kind` |
| `events` | events outside the clip, windows that do not close | the events file |
| `through` | limbs passing into the body | `collision` |

A check whose part of the config is missing is skipped.

## The config

One JSON file for each character. **Write only what is the character's own**: everything left out takes the general value in `defaults.py`. `{}` is a valid config and gives the checks that need nothing. A section name that nothing reads is refused, so a typing mistake shows. Names that start with `_` are comments.

The checker itself always takes a config. The app also checks a model that has none. For that run it writes one with:

- the clips' frame rate;
- the legs it finds by the bones' names (hip, knee, ankle and toe, with skin on the foot);
- `feet.sliding_clips`: the looping clips whose names say the character moves (walk, run, jog, sprint, strafe, crawl), or say only that they repeat (loop, cycle) without saying that it stays (idle, stand, hold, breathe);
- `feet.float_max_m` so high that a body off the floor is no fault, because a GLB does not say which clips leap.

Everything else is the general value, so arms and hands are not checked. Such a run uses the checker that comes with the app; a model with a config of its own is checked by the copy that the app's `checker_dir` setting names. A config of your own takes the place of the app's one whole: name the legs in it too.

Units are metres, degrees and seconds. Axes are the GLB's: +Y up, +Z the way the character faces, +X its left. Bones are named exactly as the GLB names its nodes. A bone's long axis is its own +Y, which is what an export from Blender gives.

A small example, for a character with two legs:

```json
{
  "fps": 24,
  "legs": [
    {"hip": "thigh.L", "knee": "shin.L", "ankle": "foot.L", "toe": "toe.L", "sole": ["foot.L", "toe.L"]},
    {"hip": "thigh.R", "knee": "shin.R", "ankle": "foot.R", "toe": "toe.R", "sole": ["foot.R", "toe.R"]}
  ],
  "joint_limits": [{"bones": ["neck", "head"], "from_rest_max_deg": 60}],
  "feet": {"travel_mps": {"walk": 1.2}},
  "tell": {
    "hits": {"hit_window_start": {"kind": "arm", "part": "hand.R"}},
    "limbs": {"arm": ["upper_arm.L", "upper_arm.R"]},
    "min_tell_s": {"unnamed": 0.5, "arm": 0.4}
  }
}
```

`samples/sample_checker.json` in the app's folder is a whole one that works.

| Section | What it holds |
|---|---|
| `fps` | Frames a second, used when the events file has none. |
| `sample_hz`, `mesh_hz` | How often the bones and the skin are measured in a second. |
| `floor_y`, `forward` | The floor's height; the way the character faces. |
| `face_prefix` | Clips whose name starts so are face clips. |
| `tolerance` | What is let pass as rounding: `angle_deg`, `zero_deg` (for a joint that may not turn at all), `ratio`, `ellipse`, `mm`. |
| `arms` | One entry for each arm: `side` ("L" or "R"), `upper`, `fore`, `hand`, `fingers` (`{"index": [three bones], ...}`, at least two fingers of three bones, the thumb's side first), and if there are any `thumb` (three bones), `thumb_hinge_axis`, `twist_bone`, `chest`. An arm without such fingers goes under `joint_limits` instead. |
| `arm_limits` | `[lowest, highest]` for each measure of an arm, or `null` to measure without a limit. Finger measures may differ by joint: the key is a part of the bone's name, such as `"_01"`. |
| `legs` | One entry for each leg: `hip`, `knee`, `ankle`, `toe`, and `sole`, the bones whose skin stands on the floor. |
| `knee` | `bend` limits, and `off_foot_max_deg`, how far a bent knee may point away from its foot. |
| `joint_limits` | A list of `{"bones": [...], "from_rest_max_deg": n or null}`: how far a joint may turn from the rest pose. |
| `jaw` | `bone`, `shut` (its rotation when shut, x y z w), `open_sign` (1 or -1), `max_deg`, `face_bones`, `bite_clips` (clips in which it may be open). |
| `feet` | Limits for feet and floor. `travel_mps`: `{clip: metres a second}` that the game moves the character in a clip animated in place. `sliding_clips`: clips in which the feet slide on purpose. `airborne`: `{clip: [[event, event], ...]}`, the stretches with no foot down; `"end"` is the last frame. |
| `pops` | The most a bone may turn or move in one frame. `helper_bones`: parts of names of bones that only spread a twist. |
| `joins` | The largest gap allowed between clips. `stances`: `{gun: [clip, frame]}`. `loops`: looping clips the events file does not mark. |
| `weapons` | `guns`: `{name: {"muzzle", "bore", "up"}}` in the gun's own axes. `target`: where shots should go. `aim`: another kind of target for some clips: mode `player`, `feet`, `lane`, `sweep` or `bone`. `mounts`: `{name: "gun/hand bone"}` for a weapon made of others. |
| `tell` | Warning before a hit; see below. |
| `kinds` | Which of the events file's `bone_sets` a clip of each kind must key; `optional`: bones it may key. |
| `windows` | Pairs of events that open and close something. `may_continue`: closing events that may stand alone. |
| `collision` | `parts`: `{part: [bones]}`, each with everything under it that is not another part. `movers`: the parts tested against the others. `ignore`: pairs that are joined or may touch. `body_meshes`: the names of the skinned mesh nodes to test. `soft_parts` have the larger tolerance. `guns`: `{name: path of its GLB}`. |
| `allow` | Faults someone accepted; see below. |

## Hit windows: what hits

A window is judged by the first of these that names its part:

1. the event's own `hand`;
2. the clip's `contact_damage.parts` in the events file (bone names);
3. the config's `tell.clip_parts` for that clip: `{clip: {"parts": [bones]}}`;
4. the config's `tell.hits` entry for that event name: `{event: {"kind", "part"}}`, where `{hand}` in `part` stands for the event's hand.

A window none of them names is reported in a note and gets no part test. Shots and streams need no part.

`tell.limbs` turns the named bones into a kind: all under one limb root is that limb; anything wider is `body`. `tell.min_tell_s` holds the warning each kind needs; `unnamed` stands for every kind it does not name.

- **A limb** must not already be striking until `min_windup_s` after the warning starts.
- **The whole body** has no limb test. The character must be travelling while the window is open: inside the attack's `travel`, or driving into it with the named parts advancing `body_advance_m` toward the front.

## One attack across several clips

Clips are one attack when, in this order:

1. they share `contact_damage.group` in the events file;
2. the config lists them in `tell.attack_chains`: `{name: [clips]}`;
3. a window is open where one clip hands over and the next opens already hitting.

Its warning runs from the start of the first clip to the first frame that can hit, and is judged once, on the clip holding that frame. A one-clip attack is warned from the first clear movement. Name the group in the events file when a middle clip is the only one with a window, or its lead-in cannot be found.

## Allow list

`allow` records a fault someone accepted: `{"clip", "check", "frames": [first, last], "reason"}`, with optional `what` (text in the fault) and `up_to` (fails again if worse). It must cover every offending frame.

## The events file

A JSON object: `fps`, `clips`, and optionally `bone_sets` (`{"face": [bones], "legs": [...], "upper_body": [...]}`) and `attachments` (`{prop: {bone: 4x4 matrix}}`, row by row). Each entry of `clips` may hold:

- `kind`: `full_body`, `upper_body`, `legs` or `face`; `loop`; `last_frame`; `duration_seconds`;
- `events`: `[{"frame", "event", ...}]`; `markers`: `[{"frame", "label"}]`;
- `from_clip`, `to_clip`: what it follows and leads into;
- `contact_damage`: `{"parts": [bones], "group": name}`.

The `events` check reports a clip that an events file leaves out; `{"events": []}` is enough for a clip with nothing to say.

An event may hold `arguments`, a list of what a game's call at that frame is given. The checker does not read it; the app keeps it, and a retime moves the event's frame without changing it.

### A calls file

A game may already list the moments of each clip, for its import script to put calls on them:

```json
{
  "sword_swing": {"moments": [[12, "play_sound", ["swish"]], [18, "hit_window_start", []], [22, "hit_window_end"]]}
}
```

A moment is a frame, a name and, if there are any, a list of arguments. Other keys of a clip's entry are left out. The app takes such a file wherever it takes an events file, and converts it: each moment becomes an event with its `arguments`. A row belongs to the clip of the same name, or else to the one clip whose name gives the row's once every `.` in it is written `_`; rows that fit no clip are left out, and the app's **Info** tab names them. A clip without a row gets an entry with no events, so leaving it out is no fault. The file is only read.

**The checker itself reads only the events form.** Run from the console, give it an events file, not a calls file.

## The report

`--json` writes everything measured. Each fault has `check`, `text`, `severity`, `frame` (the worst one), `span`, `value` and `limit`.
It may also have:

- `parts`: the bones at fault, the worst first;
- `series`: `{"frames": [...], "values": [...]}`, the measured value over the clip, about one a frame;
- `floor`: the floor's height, for feet and floor;
- `path`: for a sliding foot, `points` as `[frame, x, z]` over the ground, and `metres_per_frame`, how fast the ground goes by.

The app reads the parts from `text` when a copy of the checker does not give them, and shows the worst value alone without `series`.

## Not covered

Clothes against the body; parts that are joined (arm on its shoulder, shin in its own thigh); cross-fades and layer blends; game-side travel, projectiles and hit shapes; how a move looks.
