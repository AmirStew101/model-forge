// The pages of the Help window, in the order shown. Each is Markdown. The words match those in tips_text.js.

export const HELP = [
	{
		title: "Setting up",
		hasSetup: true,
		text: `
The **Setup** panel shows what the app needs, whether it was found, and what to do when it was not. It opens by itself until
there is a model and nothing needed is missing. You can always open it here or at the bottom of the list in Settings.

**What the app needs**

- **Windows 10 or 11** and **Python**. If you are reading this in the app, both are there.
- **Blender**, a free program from blender.org. It does the edits and measures models. Without it you can still look at models,
  compare them and take notes.

**What is good to have**

- **An AI** that works on your notes. You choose which: a program that can do work by itself, signed in with your own account.
  The Setup panel lists the ones it finds. Without one, everything except **Send to AI** works.
- **Your game’s folder**, for **Send to game**.
- **A shortcut on the Desktop** that starts the app.

**Step by step**

1. Install Blender, then press **Check again** in the Setup panel. The app looks for it in the usual places. If it does not find
   it, press **Browse…** and choose the file named blender.exe.
2. If you want an AI that is on this PC, choose it in the Setup panel. Under it is what it still needs, such as signing in, with
   a button for each. The app notices by itself when that is done.
3. Press **Open the sample model**. A small character opens and plays. Try things on it; it is only there for that.
4. Press **Add your model…** to bring in a character of your own. All it takes is one file: a GLB, or an FBX, OBJ or Blender
   file. The other fields can stay empty and be filled in later, in Settings on the **Model** tab.

**What the app does by itself**

With only the model’s file, it lists the clips under headings taken from their names. **Run checks** looks for sudden
jumps in every bone and, when it finds legs by the bones’ names, for feet that slide or sink and knees that bend the wrong
way; a walk on the spot is not counted as sliding.

A clip loops when its name says so (such as idle or walk) and it ends where it starts; what the events file says wins.

A model added from a GLB inside your game’s folder already has its **Send to game** place, which you can change in Settings.

**What a file of your own adds**

Give it the model’s name and keep it beside the model, and it is filled in when you add the model. For a model in hero.glb:

- **A Blender file** (hero.blend): the one the character is made in, so edits start from it.
- **An events file** (hero_events.json): when things happen in each clip. It gives the timeline its beats and hit windows,
  and can say which part of the body a clip moves and what is held. A game’s own list of the moments in each clip
  (hero.calls.json) works too.
- **A checker config** (hero_checker.json): the limits of the character’s joints, such as elbows, wrists and fingers, and
  everything else the checker can do.
- **A balance config** (hero_physics.json): more about its weight and feet. **Balance** works without it.

**When something does not work**

- Open Setup and press **Check again**. Each line says what is wrong and what to do.
- A grey control says why it is grey when you rest the pointer on it.
- A bar under the top bar says when the app was updated and has to restart. **Restart now** does it for you.
- A message over the picture of the model says why something failed. The details are in the folder **logs**, beside the app.
- An AI helper can set the app up for you: point it at the file **AGENTS.md**, beside the app.
`,
	},
	{
		title: "Where the app looks",
		text: `
Every default is a general place: beside the file you chose, inside the app’s own folder, or where programs are usually
installed. It is never a folder of one person’s PC. A place you give is used instead, and clearing it goes back to the
default. The two exceptions, a model’s files and its props, are in the table.

| What | Where the app looks by itself | To use another place |
|---|---|---|
| Blender | Where it is usually installed, also from Steam or the Microsoft Store | **Settings**, **Programs** |
| The animation checker and the modeling scripts | The copies that come with the app | **Settings**, **Programs**. A folder without the tool in it is passed over, and a model without a checker config of its own is always checked by the app’s own copy. |
| A model’s Blender file, events file, checker config and balance config | Beside the model’s file when you add it, named after it. For hero.glb: hero.blend, hero_events.json or hero.calls.json, hero_checker.json, hero_physics.json | The fields when you add the model, and later **Settings**, **Model**. A cleared field means that the model has none; the app does not look again. |
| A model’s props | The model’s folder, then the folder of its events file | **Look in another folder…** under **Manage props…**. That folder is looked in as well, after the other two. **Choose its file…** takes a file for one thing. |
| A model’s place in the game | The file it was added from, when that is a GLB inside your game’s folder | **Settings**, **Send to game** |
| Your game’s folder | Nowhere: there is none until you choose it | **Settings**, **Programs** |
| An AI program | Where it is usually installed | **Settings**, **AI** |
| The folder the AI works in | The folder ai inside workspace | **Settings**, **AI** |
| Your models, notes and settings | The folder workspace inside the app’s folder | They stay there |
`,
	},
	{
		title: "The window at a glance",
		text: `
Model Forge is where you look at a character’s animations, say what is wrong, and get it changed.

Start it with the **Model Forge** icon on the Desktop, or with **Model Forge.exe** in its folder. Closing the window ends it. If something is still being worked on, that
is finished first.

- **Left:** the clips. A clip is one animation. Click one to show it. The other tab lists the parts of the model.
- **Middle:** the model, playing the clip you picked.
- **Under it:** the timeline of that clip, from its first frame to its last.
- **Right:** your notes, the faults the checks found, balance, what changed, the model itself, and facts about the clip.
- **Top:** which model and which version you are looking at, and what you can do with it. What the app is doing in the
  background, and what it has to tell you, shows over the model.

Rest the pointer on anything for a moment and it tells you what it does. When a control is grey, the same description
says why, and what to do about it. Right-click almost anything to see what you can do with it.

A usual round goes like this: pick a clip, play it, stop where something is wrong, write a note, send it to the AI, look
at the result beside the old one, and accept or reject it.
`,
	},
	{
		title: "Playing and scrubbing",
		text: `
Press **Space** to play or pause. The left and right arrow keys go one frame back or on.

Click anywhere on the timeline to go to that frame, or drag along it to move through the clip by hand. The buttons above
it play at full, half or quarter speed. With **Loop** on, the clip starts again when it ends.

The ticks with names are **beats**: moments that matter, such as a wind-up or a step. They come from the model’s events file. An
orange bar marks the frames on which an attack can hit. **First hit** tells how long after the start that is.

To mark a **section**, hold Shift and drag along the timeline. A new note is then about those frames.
`,
	},
	{
		title: "Cameras",
		text: `
- **Free** is a camera you move yourself. Drag to turn around the model, turn the wheel to come closer, and drag with the
  right button to slide sideways.
- **Player front**, **Player behind** and **Side** show what a player sees standing there, at eye height.
- **Follow** moves the camera along with a clip that travels, so the model stays in the picture.
- **Skeleton** draws the bones over the model.

If you lose the model, right-click the view and choose **Reset view**.

How high the player’s eyes are and how far away the player stands can be changed in Settings.
`,
	},
	{
		title: "Versions and compare",
		text: `
Every delivery of a model is kept as a numbered **version**, and none is ever overwritten. Pick one at the top to look at
it. One of them is the **current** version: edits and the AI always start from that one.

**Check for new file** looks at the file the model came from and brings it in as a new version if it has changed. **Add
version…** adds any other file of the same model, for example an older one.

**Compare** plays two versions side by side, in step. The one you are looking at is on the right. In the clip list, a blue
dot marks clips that move differently between the two. The **Changes** tab lists them and says how much.

The picker marks the current one. To make another version the current one, look at it and press **Make current** beside the
picker.
`,
	},
	{
		title: "Checks and faults",
		text: `
**Run checks** measures every clip of the version you are looking at. It works on any model, and without a file of your
own it finds:

- sudden jumps, where a bone pops between two frames
- feet that slide or sink, and knees that bend the wrong way, on the legs it finds by the bones’ names. A walk on the spot is
  not counted as sliding, and knees are judged only when the legs are bent a little in the rest pose.

A **checker config**, a file of your own with this character’s limits, adds:

- joints bent past what the body can do, such as elbows, wrists and fingers
- parts that pass through each other
- attacks that hit sooner than they should
- everything else the checker can do

It takes a few minutes, and you can go on working meanwhile. A line over the picture then says what was
found. To measure only one clip, right-click it in the list.

Faults show as red bars on the timeline and as a list in the **Faults** tab. Click one in either place to **pick** it:

- Its parts are selected, its frames are marked as a section, and the clip stops where it is worst.
- A card under it says what was measured, the value, what is allowed, and how far past that it is.
- The view shows it where it happens. **Fault** over the view turns this off and on again.

**What the fault view draws.** The parts at fault are red. For a joint past its limit, the green fan is what is allowed, the red
one is what is too much, and the hand points at the value; a small fault is drawn a little larger, and the number beside it is
exact. For a jump, the blue part is just before it and the red one just after. For the floor, the square is the floor and the rod
is how far the lowest point is from it. For a foot that slides, the green disk is how far it may go and the line is how far it
goes. A fault about events or about where clips meet has only its card. The marks move as you play. When your own copy of the
checker gives only the worst value, they stay at that one and say its frame. They show what was measured: change the clip, and
the next check measures it again.

**Ignore** puts a fault you can live with under **Ignored**, and it is not counted any more, in every version of the model. It is the
same fault as long as the same thing is measured on the same part of the same clip, whatever the numbers and frames; only an
event's fault goes with the frame the event is on. When a check of the current version no longer finds it, it is gone from there too. **Unignore** lists it again. Faults that the checker config
allows are there as well, with the reason; those are changed in the config.

**Fix…** is there when the app can work out a change that removes the fault for certain, without an AI. It tries the change
out with the checks on every clip of the model, which takes longer the more clips there are, says exactly what would change,
and makes it only when you press **Apply**: a new version that waits for
**Accept** or **Reject**. It does this for a joint of the arms, the back or the head past its limit, a bone that is off its joint, a
single frame on which a part stands out, a loop or a join that does not meet, too little warning before a hit, and an event
outside its clip. When no change removes the fault without making another, or making one worse, on any clip, it says which and changes nothing: fix
that one first. Feet, knees and parts that pass
through each other need an eye: use **Pose**, or write a note.

A checker config is set in Settings, on the **Model** tab. For a model without one, **Info** says what is checked.
`,
	},
	{
		title: "Notes and the AI",
		text: `
Stop on the frame where something is wrong and write what you see in the **Notes** tab. You never have to name the clip:
the note is on the clip and frame showing, or on the section you marked.

**Send to AI** gives the note to the AI. It changes only that clip. If it touched anything else, the app puts that back
and tells you. The note shows how long it has been working and what it is doing; **Cancel** stops it.

Only one change can be made at a time. While the AI works or a result waits, sending another note is off.

A note is **open**, **in work** or **done**. Accepting a result marks its note done.

**Which AI?** The AI is a program of your own choosing, one that can run commands and write files by itself. You choose it in
Settings, on the **AI** tab, where you can also sign in to it. A command of your own works too, for example for a model that runs on your PC.

Whichever you use, the app makes sure of this: only the note’s clip changes, and only its parts when it names some. Everything
else is put back. The result is checked, and it waits until you accept it.

What the app cannot promise is how well the program stays inside its work folder, because that depends on the program. The
**AI** tab says it for each one, and also what the program sends where.
`,
	},
	{
		title: "Results: Accept and Reject",
		text: `
When a change is finished, a green bar appears at the top and the result opens beside the version it was made from: the old
one on the left, the result on the right. The **Result** tab says what was changed and what the checks found.

- **Accept** makes the result the current version.
- **Reject** turns it down. The model stays as it was. You can add a line about what is still wrong, and then send the same
  note again.

Until you decide, nothing is replaced, and no other change can start.
`,
	},
	{
		title: "Parts and sections",
		text: `
The **selection** is what you mean to edit: some parts of the body, on some frames. The bar above the timeline says it in
words, such as “jaw, head · frames 10–20”.

**Parts.** Click the model to select the part under the pointer; it takes on a color. Ctrl+click adds another, and a click
beside the model forgets them. The **Parts** tab on the left lists all of them by name. There, Shift+click takes everything
in between, and a click on a heading takes the whole group.

Right-click a part and choose **Select all parts below** to take everything that hangs on it as well: on an elbow the forearm,
the hand and every finger. **Select all parts above** takes the rest of the body instead. Both also work with several parts
selected.

**Frames.** Choose **This frame**, **Whole clip**, or mark a **section** by holding Shift and dragging along the timeline.

What the selection does:

- A new note is about it. The note shows the parts as small labels, and the AI may then change only those parts.
- **Pose** works on it.
- Right-click and **Check this part** lists only the faults that are on it.
`,
	},
	{
		title: "Posing by hand",
		text: `
For small changes that are not worth sending to the AI.

1. Select a part, and go to the frame you want to change.
2. Turn on **Pose** above the timeline. A handle appears on the part.
3. Drag a ring to turn it: green **twists** it about its own length, red **bends** it, blue turns it to the **side**. Choose
   **Move** to get arrows that push it instead. The small panel has the same as numbers.
4. Choose where it applies: this frame, the section, or the whole clip. **Blend** is over how many frames the change comes in
   and goes away again.

You see the change at once when you play. You can change several parts before you press **Apply**, which makes a new version
to accept or reject. **Discard** drops everything you did. **Ctrl + Z** takes back one change at a time.

The panel keeps out of the way of the part you are working on. Drag it by its title to put it somewhere else.

Several selected parts turn and move as one. The handle is on the part you selected first, or on the one it hangs on when
that is selected too. An elbow with all parts below it turns as a whole arm about the elbow; two hands keep their places to
each other and turn about the first. On a section or the whole clip, separate parts get the change of the frame you made it
on, so where the clip moves them apart they do not stay together.

Right-click the part or the handle to switch between turning and moving, put a part back, undo, apply or discard.

A clip that moves only the face, the legs or the upper body takes no other parts. Pose is then grey and says so.
`,
	},
	{
		title: "Props",
		text: `
A **prop** is a thing shown on a bone, such as a sword in a hand, so that you can judge a clip with it. It is never written
into the model, its animations or the game, and no check and no AI edit changes it.

**Props** at the top of the window lists the props of this model and everything you can do with them. The **Info** tab has the
same list in short.

**Add one.** The app looks in the model’s own folder and in the folder of its events file, and lists what it finds under
**Found**. **Add** puts it where the events file says; **Add…** lets you choose the bone when nothing says it, which is usually
a hand. For any other file press **Add prop**. If your props are somewhere else, press **Look in another folder…**; the folder
is kept for this model. When the clips name something whose file was not found, **Choose its file…** takes it from you.

**Place it.** A prop you add sits on the bone just as its file was made, which is seldom right for a hand.

1. Press **Place** beside the prop, or right-click the prop in the view and choose **Place**. A handle appears on it.
2. Drag an arrow to move it. Choose **Turn** for rings that turn it. The small panel has the same as numbers, with **−** and
   **+** for small steps.
3. Press **Done**. Every change is kept at once. **Ctrl + Z** takes back one at a time, and **Put back** all of them since you
   pressed Place.

It is then in that place in every clip. A thing held in both hands is two props, and each is placed by itself.

**Choose when it shows.** Each prop has a picker. **Auto** does as the clip’s events say, so a sword appears and vanishes when it
does in the game; when the events say nothing about it, it shows. **Shown** and **Hidden** keep it one way.

Props belong to **groups**. A group is what a clip’s events call the thing, such as “sword”; that is how Auto knows which prop
is meant. The left and the right one share a group. **Change…** puts a prop on another bone or in another group, and **Remove**,
pressed twice, takes it off the model.
`,
	},
	{
		title: "Retime",
		text: `
Retime changes **when** things happen in a clip, without changing the poses.

1. Turn on **Retime** above the timeline.
2. Drag a beat left or right. The motion before it is stretched and the motion after it squeezed, or the other way round.
   The beats beside it stay where they are.
3. Hold **Alt** while dragging to move everything after the beat too, which makes the clip longer or shorter.
4. Drag the end of the clip to stretch or squeeze its last part.

You see the new timing at once when you play. **Apply** makes a new version of it, which you then accept or reject.
**Discard** puts the old timing back. Going to another clip also drops it.

With the arrow keys, the beat you clicked last moves one frame at a time. **Ctrl + Z** takes back one move at a time.

Retime is grey when you are looking at a version that is not the current one, while a change is being made, and while a
result waits.
`,
	},
	{
		title: "Balance",
		text: `
Turn on **Balance** over the view to see whether the body is held up. It is there to help your eye; it changes nothing.

- The yellow ball is the middle of the body’s weight. The yellow disk is the spot on the floor under it, and the thin yellow
  line is its way through the clip.
- The area under the feet is what holds the body up.
- The blue square is where the floor has to push back for the body to move as it does. While it is inside the area, a body
  that leans is still held.
- A purple line shows the path a thrown thing would take during a jump.

The area is green while the body is held, amber while only one of the two marks is inside, and red while both are outside. The
band on the timeline has the same colors, and is empty where all is well. A walk shows color in every step, because walking is
falling and catching yourself. Only what goes far enough, for long enough, is listed in the tab.

A clip has to be measured first. Press **Measure** in the **Balance** tab. The tab then lists the moments worth a look; click
one to go to it. A punch or a lunge may lean outside its feet on purpose, so what counts is how it looks.
`,
	},
	{
		title: "The model itself",
		text: `
The **Model** tab is about the model instead of its clips.

**Audit** measures it in Blender: how many triangles, how large the textures are, whether every point of the skin follows a
bone, and what is broken. What must be fixed comes first. Click a line about a mesh to color that mesh in the view. Under
**Limits** you can set how large things may get, and poses to test the skin in.

Over the view, **Clay** shows the shape without its textures, and **Wireframe** shows the triangles.

A note written here is about the model, for example “the hands are too large”. The AI then changes the model in its Blender
file, and the clips are put back onto it as they were. Because it works from that file, the app first checks that the file
has everything the GLB has. If something is missing it says what, and asks before it sends the note. Read the remarks at the
top of the result: they say what is different.

A new model can be a GLB, or an FBX, OBJ or Blender file. Choose **Add model…** at the end of the model picker.
`,
	},
	{
		title: "Send to game",
		text: `
**Send to game…** copies the current version into your game’s folder and then runs a program of the game’s own, if you gave
one. It always shows first which files it will write, which of them are overwritten, and what will run. Nothing happens
before you press **Send**. Copies of overwritten files are kept for a week.

A model added from a GLB inside your game’s folder is already set to go back to that file. For the others, and to change
it, use Settings, on the **Send to game** tab. The button is grey while there is no place, while a result waits, and while
something is being done with the model.

When it is finished the app says so in one line. If the program failed, the files stay in the game, and the app shows what
the program said.
`,
	},
	{
		title: "Settings and panels",
		text: `
**Settings** (the gear at the top) has six tabs. The first three are about the app:

- **Programs:** where Blender, the checker and your game are. A green tick means it was found. “Not set” is
  no fault; the line under it says what does not work without it.
- **AI:** which AI works on your notes, with which model, and whether your user name is kept from it.
- **View:** the player’s eye height and distance, the floor grid, the background, how long the pointer rests before a
  description opens, whether the window opens maximized, and the panel sizes.

The other three are about the open model:

- **Model:** its name, its files, how far the player stands from it, and what the audit measures it against.
- **Props:** the things it holds.
- **Send to game:** where it goes in your game, and what runs after it.

A change is kept as soon as you make it, or when you leave a text box. **Browse…** lets you choose a file or folder instead of
typing where it is.

Drag the lines between the panels to change their sizes, and double-click one to put it back. The small arrows on the side
lines fold a panel away and bring it back.
`,
	},
	{
		title: "Keys",
		text: `
| Key | What it does |
|---|---|
| Space | Play or pause |
| ← → | One frame back or on; with Retime on, move the beat you clicked |
| Alt + ← → | With Retime on, move the beat and everything after it |
| ↑ ↓ | The clip before or after |
| Shift + drag on the timeline | Mark a section |
| Ctrl + click on the model or a part | Add it to the selection, or take it out |
| Shift + ↓ | Select all parts below the selected ones too |
| Shift + ↑ | Select all parts above instead: the rest of the body |
| Ctrl + Z | Undo the last change to the selected parts, a pose, a new timing or the place of a prop |
| Ctrl + Y or Ctrl + Shift + Z | Bring back what you undid |
| Ctrl + Enter | Add the note you are writing |
| Esc | Close a menu, a window or a description |
| F1 | Help |
| Ctrl + R or F5 | Load the page again |
`,
	},
];
