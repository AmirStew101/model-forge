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

**What else a model can have**

- **A Blender file:** the one the character is made in, so edits start from it.
- **An events file:** says when things happen in each clip. It gives the timeline its beats.
- **A checker config:** the character’s limits, for **Run checks**.
- **A balance config:** more about its weight and feet. **Balance** works without it.

**When something does not work**

- Open Setup and press **Check again**. Each line says what is wrong and what to do.
- A grey control says why it is grey when you rest the pointer on it.
- A bar under the top bar says when the app was updated and has to restart. **Restart now** does it for you.
- A message at the top of the window says why something failed. The details are in the folder **logs**, beside the app.
- An AI helper can set the app up for you: point it at the file **AGENTS.md**, beside the app.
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
- **Top:** which model and which version you are looking at, and what the app is doing in the background.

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

To make another version the current one, look at it, right-click the version picker and choose **Make current**.
`,
	},
	{
		title: "Checks and faults",
		text: `
**Run checks** measures every clip of the version you are looking at. It finds:

- joints bent past what the body can do
- pops, where a part jumps between two frames
- feet that slide while they stand
- parts that pass through each other
- attacks that hit sooner than they should

It takes a few minutes, and you can go on working meanwhile. To measure only one clip, right-click it in the list.

Faults show as red bars on the timeline and as a list in the **Faults** tab. Click one to go to it. Under **Accepted** are
faults somebody has said are fine, with the reason.

The checks need a **checker config**, a file with the character’s limits. It is set in Settings, on the **Model** tab.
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

**Frames.** Choose **This frame**, **Whole clip**, or mark a **section** by holding Shift and dragging along the timeline.

What the selection does:

- A new note is about it. The note shows the parts as small labels, and the AI may then change only those parts.
- **Pose** works on it.
- Right-click and **Check this part** lists only the faults that name it.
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
to accept or reject. **Discard** drops everything you did.

The panel keeps out of the way of the part you are working on. Drag it by its title to put it somewhere else.

With several parts selected they all turn by the same amount, which is an easy way to bend a back or curl a
hand.

A clip that moves only the face, the legs or the upper body takes no other parts. Pose is then grey and says so.
`,
	},
	{
		title: "Props",
		text: `
A **prop** is something the model holds, such as a sword. Props are only for looking: they are never part of a version, a check
or an AI edit.

The list is in the **Info** tab, and in the menu when you right-click the view. **Auto** shows a prop when the clip says it is
in the hand, so it appears and vanishes when it does in the game. **Shown** and **Hidden** keep it one way.

To add one, open **Settings**, go to **Props** and press **Add prop**. Give it a name, choose its GLB file, and choose the bone
it is attached to, which is usually a hand. **Manage props…** in the Info tab and in the view’s menu goes straight there.

Props belong to **groups**. A group is what a clip’s events call the thing, such as “sword”; that is how Auto knows which prop
to show. The left and the right one share a group.

If the clips name something that has no prop yet, it is listed under **From the events file**. Choose its file there, and the
app puts it in the right place in each hand. **Change…** puts a prop on another bone or in another group.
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

With the arrow keys, the beat you clicked last moves one frame at a time.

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

Where the files go is set for each model in Settings, on the **Send to game** tab. The button is grey until that is filled in,
while a result waits, and while something is being done with the model.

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
  description opens, and the panel sizes.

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
| Ctrl + Enter | Add the note you are writing |
| Esc | Close a menu, a window or a description |
| F1 | Help |
`,
	},
];
