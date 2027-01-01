// Every description in the app, in one place: what each control does, and why a control is off.
//
// TIPS is read by the hover descriptions, the right-click menus and Settings. An entry is {name, text, keys?}: the
// control's name, one or two plain sentences, and the key that does the same. Edit the words here and nowhere else.

export const TIPS = {
	// Top bar
	model: {
		name: "Model",
		text: "The character or item you are working on. Pick another one here, or add a new one at the end of the list.",
	},
	version: {
		name: "Version",
		text: "Every delivery of this model is kept as a numbered version. Pick one to look at it. A version marked "
			+ "“pending” is a result that waits for you to accept or reject it.",
	},
	add_version: {
		name: "Add version…",
		text: "Adds another file of this same model as a new version, for example an older delivery to compare with.",
	},
	compare: {
		name: "Compare",
		text: "Plays two versions side by side, in step and from the same camera. The version you are looking at is on "
			+ "the right.",
	},
	compare_with: {name: "Compare with", text: "The version that plays on the left, beside the one you are looking at."},
	check_file: {
		name: "Check for new file",
		text: "Looks at the file this model came from. If it has changed since the last version, it is brought in as a "
			+ "new version.",
	},
	run_checks: {
		name: "Run checks",
		text: "Measures every clip of this version for sudden jumps, and for feet that slide or sink and knees that bend "
			+ "the wrong way; a checker config adds more, such as joint limits. Faults show as red bars on the timeline. Takes "
			+ "a few minutes.",
	},
	send_game: {
		name: "Send to game…",
		text: "Copies this model into your game’s folder and runs the game’s own bring-in command. It first shows exactly what "
			+ "will be written; nothing happens before you agree.",
	},
	send_confirm: {name: "Send", text: "Writes the files listed here and runs the command."},
	send_no_events: {
		name: "Events stay behind",
		text: "This model’s events came from the game’s own list of moments, which the app reads and does not write. The game keeps its own times, so a moment you moved with Retime happens there at its "
			+ "old time until you change it in that file.",
	},
	send_with_losses: {
		name: "Send anyway",
		text: "Sends the note although the things listed here will be missing from the result. You can still reject the result.",
	},
	refresh_page: {
		name: "Refresh",
		text: "Loads the page again, on the same model, version, clip and frame. It waits while something is not applied or "
			+ "sent yet.",
		keys: "Ctrl+R, F5",
	},
	settings: {name: "Settings", text: "Where the app finds its programs, how the view looks, and this model’s files."},
	help: {name: "Help", text: "Explains every part of the app in a few sentences, and lists the keys.", keys: "F1"},
	restart_now: {
		name: "Restart now",
		text: "Starts the app again as its new version and loads this window again. It takes a few seconds. What you are writing "
			+ "or changing is not lost: then the window waits until you say so.",
	},
	restart_later: {name: "Restart when the job is done", text: "Lets the running job finish, and then restarts the app by itself."},
	reload_page: {name: "Load again", text: "Loads this window again. What is not added or applied yet is lost."},
	setup_mark: {
		name: "Setup",
		text: "Something the app needs is missing on this PC. Opens Setup, which says what it is and how to fix it.",
	},
	message: {name: "Message", text: "The last thing the app had to tell you."},
	dismiss: {name: "Dismiss", text: "Clears this message."},
	jobs: {
		name: "Working in the background",
		text: "What the app is doing right now and for how long. You can keep looking around while it works.",
	},

	// Result bar
	result_version: {
		name: "Result",
		text: "A finished change that waits for your decision. Nothing is replaced until you accept it.",
	},
	result_open: {
		name: "Open the comparison",
		text: "Shows the result beside the version it was made from, on the clip that was changed.",
	},
	accept: {name: "Accept", text: "Keeps this result. It becomes the model’s current version, and its note is marked done."},
	reject: {
		name: "Reject",
		text: "Turns this result down. The model stays as it was, and the note is open again so it can be sent again.",
	},
	reject_reply: {
		name: "What is still wrong",
		text: "One line for the AI about what to do differently. You can leave it empty.",
	},
	reject_confirm: {name: "Reject", text: "Turns the result down and adds your line to the note."},
	reject_cancel: {name: "Cancel", text: "Goes back without rejecting."},

	// Clips
	clip_filter: {
		name: "Filter",
		text: "Shows only the clips whose name holds these letters, or the clip with this number.",
	},
	clip: {
		name: "Clip",
		text: "One animation. Click to show it, or step through the list with the arrow keys. Right-click for more.",
		keys: "↑ ↓",
	},
	mark_changed: {name: "Changed", text: "This clip moves differently from the same clip in the other version."},
	mark_new: {name: "New", text: "The other version does not have this clip."},
	mark_notes: {name: "Notes", text: "How many notes on this clip are not done yet."},
	mark_faults: {name: "Faults", text: "How many faults the checks found on this clip."},

	// View
	camera_free: {
		name: "Free",
		text: "A camera you move yourself: drag to turn, turn the wheel to come closer, drag with the right button to slide.",
	},
	camera_front: {name: "Player front", text: "What a player sees standing in front of the model, at eye height."},
	camera_behind: {name: "Player behind", text: "What a player sees standing behind the model, at eye height."},
	camera_side: {name: "Side", text: "What a player sees standing at the model’s left side, at eye height."},
	follow: {
		name: "Follow",
		text: "The camera moves along over the floor with the model, so a clip that travels stays in the picture.",
	},
	skeleton: {name: "Skeleton", text: "Draws the model’s bones as lines over it."},
	balance: {
		name: "Balance",
		text: "Draws where the body’s weight is and what holds it up. The yellow ball is the middle of the weight. The area under "
			+ "the feet is green while the body is held, amber while it leans, and red while nothing keeps it from falling.",
	},
	balance_ball: {name: "Middle of the weight", text: "The point the whole body balances around."},
	balance_point: {
		name: "Under the weight",
		text: "The spot on the floor straight under the middle of the weight. Standing still, it has to be inside the area.",
	},
	balance_pressure: {
		name: "Where the floor pushes",
		text: "Where the floor has to push back for the body to move as it does. While it is inside the area, a leaning body is "
			+ "still held.",
	},
	faultView: {
		name: "Fault",
		text: "Draws the picked fault on the model: its parts in red, what is allowed in green and what is too much in red. A "
			+ "small fault is drawn a little larger than it is; its number is exact. Goes on by itself when you pick a fault.",
	},
	clay: {name: "Clay", text: "Shows the model in one plain color without its textures, so you can judge its shape."},
	wireframe: {name: "Wireframe", text: "Shows only the edges of the triangles the model is made of."},
	reset_view: {name: "Reset view", text: "Goes back to the free camera with the whole model in the picture."},

	// Playing
	play: {name: "Play / Pause", text: "Plays the clip or stops it on the frame showing.", keys: "Space"},
	step_back: {name: "Previous frame", text: "Stops and goes back one frame.", keys: "←"},
	step_forward: {name: "Next frame", text: "Stops and goes on one frame.", keys: "→"},
	speed_full: {name: "1x", text: "Plays at the speed the game does."},
	speed_half: {name: "0.5x", text: "Plays at half speed."},
	speed_quarter: {name: "0.25x", text: "Plays at a quarter of the speed."},
	loop: {name: "Loop", text: "Starts the clip again when it ends. Off, it stops on its last frame."},
	readout: {
		name: "Frame and time",
		text: "The frame showing and the last frame, then the same in seconds.",
	},
	first_hit: {
		name: "First hit",
		text: "How long after the clip starts it can first hit the player. This is the warning the player gets.",
	},

	// Retime
	retime: {
		name: "Retime",
		text: "Changes when things happen in this clip. Drag a beat along the timeline to make it come earlier or later; "
			+ "hold Alt to move everything after it too. You see it at once, and nothing is saved until you press Apply.",
	},
	pose: {
		name: "Pose",
		text: "Turn, twist or move the selected parts by hand. A handle shows on the model and a small panel has the same as "
			+ "numbers. You see it at once, and nothing is saved until you press Apply.",
	},
	edit_apply: {
		name: "Apply",
		text: "Makes a new version with this change. It waits for you to accept or reject it.",
	},
	edit_discard: {name: "Discard", text: "Drops the change and puts the clip back as it was."},
	undo: {
		name: "Undo",
		text: "Takes back the last thing you did to the selected parts, a pose, a new timing or where a prop sits. What is applied "
			+ "already is turned down with Reject instead.",
		keys: "Ctrl+Z",
	},
	redo: {name: "Redo", text: "Brings back what you undid last.", keys: "Ctrl+Y"},
	edit_summary: {name: "What you changed", text: "The change in words, before you apply it."},

	// Selection
	selection: {
		name: "Selection",
		text: "What you mean to edit: the parts of the body and the frames. A new note is about these, and Pose works on them.",
	},
	clear_selection: {name: "Clear", text: "Forgets the selected parts and frames."},
	span_frame: {name: "This frame", text: "You mean only the frame showing."},
	span_section: {name: "Section", text: "You mean the frames marked on the timeline."},
	span_clip: {name: "Whole clip", text: "You mean the clip from start to end."},

	// Pose panel
	pose_bones: {
		name: "Parts being posed",
		text: "The handle is on the first one: the part you selected first, or the one it hangs on when that is selected too. "
			+ "All of them turn and move as one with it. Drag this bar to move the panel.",
	},
	pose_turn: {name: "Turn", text: "The handle has rings, to turn the part about its own axes."},
	pose_move: {name: "Move", text: "The handle has arrows, to push the part along."},
	pose_twist: {name: "Twist", text: "Turns the part about its own length, like wringing a cloth. The green ring."},
	pose_bend: {name: "Bend", text: "Turns the part forward and back. The red ring."},
	pose_side: {name: "Side", text: "Turns the part sideways. The blue ring."},
	pose_move_axis: {
		name: "Move",
		text: "How far the part is pushed along the arrow of this color, in centimeters.",
	},
	pose_frame: {name: "This frame", text: "The change is on the frame showing and fades out on both sides of it."},
	pose_section: {name: "The section", text: "The change is on the frames marked on the timeline and fades out at both ends."},
	pose_clip: {name: "The whole clip", text: "The change is the same on every frame."},
	pose_blend: {
		name: "Blend",
		text: "Over how many frames the change comes in before and goes away after. With 0 it jumps.",
	},
	pose_reset: {name: "Put these parts back", text: "Puts the selected parts back as the clip has them. Other changes stay."},

	// Parts
	tab_clips: {name: "Clips", text: "The animations of this version."},
	tab_parts: {name: "Parts", text: "The parts of the model, to pick what you mean to edit. You can also click on the model."},
	part_filter: {name: "Filter", text: "Shows only the parts whose name holds these letters."},
	part: {
		name: "Part",
		text: "One bone and what it moves. Click selects it, Ctrl+click adds it or takes it out, Shift+click takes "
			+ "everything in between.",
	},
	part_group: {name: "Group", text: "Selects every part listed under it. With Ctrl they are added."},
	note_part: {name: "Part", text: "This note is about this part, and the AI may change only these parts. Click to select them."},
	faults_all: {name: "Show all", text: "Lists every fault of this clip again."},

	// Props
	prop: {
		name: "When it shows",
		text: "Auto does as the clip’s events say, and shows it always when they say nothing about it. Shown and Hidden keep it "
			+ "that way.",
	},
	prop_auto: {name: "Auto", text: "Does as the clip’s events say, and shows it always when they say nothing about it."},
	prop_shown: {name: "Shown", text: "Always shows it."},
	prop_hidden: {name: "Hidden", text: "Never shows it."},
	props_auto: {name: "All auto", text: "Every prop does as the clip’s events say, and shows when they say nothing about it."},
	props_shown: {name: "All shown", text: "Shows every prop all the time."},
	props_hidden: {name: "All hidden", text: "Hides every prop."},
	prop_remove: {name: "Remove", text: "Takes this prop off the model, after you press it a second time. Its file stays where it came from."},
	prop_remove_confirm: {name: "Confirm remove", text: "Press again to take this prop off the model."},
	prop_place: {
		name: "Place",
		text: "Puts this prop where it belongs in the hand: a handle shows on it in the view, to move and turn it on its bone.",
	},
	props_open: {name: "Props", text: "Opens the things this model holds, such as a sword: add them, place them and choose when they show."},

	// Placing a prop
	place_head: {name: "Prop being placed", text: "It shows for as long as you place it, and moves with its bone. Drag this bar to move the panel."},
	place_move: {name: "Move", text: "The handle has arrows, to push the prop along."},
	place_turn: {name: "Turn", text: "The handle has rings, to turn the prop about its own axes."},
	place_move_axis: {
		name: "Move",
		text: "How far the prop is from where it was when you pressed Place, along the arrow of this color, in centimeters.",
	},
	place_turn_axis: {
		name: "Turn",
		text: "How far the prop is turned from how it was when you pressed Place, in degrees. − and + turn it about the ring of "
			+ "this color.",
	},
	place_back: {name: "Put back", text: "Puts the prop where it was when you pressed Place."},
	place_done: {name: "Done", text: "Takes the handle away. The prop stays where it is; every change is kept already."},
	prop_named: {name: "Prop from the events file", text: "The clips say this is held. Choose its GLB; where it sits in the hands is already known."},
	prop_no_bone: {
		name: "Prop from the events file",
		text: "The events file names this without a bone, so it cannot be added from here. Add prop lets you choose one.",
	},
	prop_loose: {name: "Prop from the events file", text: "The clips say this is held, but not where it sits. Choose its GLB, and then the bone."},
	prop_choose_file: {name: "Choose its file…", text: "Opens a window to choose this prop’s GLB."},
	prop_found: {name: "Found prop", text: "The events file says where this sits, and its file was found."},
	prop_found_add: {name: "Add", text: "Adds this prop on the bones named here. The app copies the file."},
	props_found_add: {name: "Add all", text: "Adds every prop found here that the events file places."},
	prop_beside: {name: "Found file", text: "This lies beside the model, and nothing says where it sits. Add it and choose the bone."},
	prop_beside_add: {name: "Add…", text: "Opens the form for a new prop with this file filled in."},
	props_folder: {
		name: "Look in another folder…",
		text: "The app looks for props in the folders of the model and of its events file. Choose one more folder for this model.",
	},
	props_folder_now: {name: "Other folder", text: "The app also looks for this model’s props here."},
	props_folder_clear: {name: "Clear", text: "Stops looking in this folder. Props already added stay."},
	prop_name: {name: "Name", text: "What to call the prop."},
	prop_glb: {name: "File", text: "The prop’s GLB file. The app copies it; the file itself is never changed."},
	prop_bone: {name: "Attach to", text: "The bone the prop sits on and moves with. Type a part of its name to find it."},
	prop_add: {name: "Add", text: "Adds the prop. It sits exactly on the bone, and Place then puts it in the hand."},
	edit_working: {name: "Applying", text: "Your change is being written into a new version."},
	edit_cancel: {name: "Cancel", text: "Stops this. The model stays as it was."},

	// Timeline
	timeline: {
		name: "Timeline",
		text: "The clip from its first frame to its last. Click or drag to go to a frame. Hold Shift and drag to mark a "
			+ "section.",
	},
	marker: {name: "Beat", text: "A named moment in the clip. Turn on Retime to drag it."},
	hit_start: {name: "Hit starts", text: "From this frame the attack can hit. Turn on Retime to drag it."},
	hit_end: {name: "Hit ends", text: "From this frame the attack can no longer hit. Turn on Retime to drag it."},
	shot: {name: "Shot", text: "Something is fired on this frame. Turn on Retime to drag it."},
	footfall: {name: "Footfall", text: "A foot comes down on this frame. Turn on Retime to drag it."},
	gun: {name: "Held thing", text: "Something held appears or vanishes on this frame. Turn on Retime to drag it."},
	event: {name: "Event", text: "The game does something on this frame. Turn on Retime to drag it."},
	hit_bar: {name: "Hit window", text: "The frames on which this attack can hit."},
	balance_band: {name: "Balance", text: "Marks the frames on which the body leans or falls. Empty means it is held up."},
	balance_leaning: {
		name: "Leaning",
		text: "The body is outside its feet but its motion holds it, or the other way round. Steps of a walk do this.",
	},
	balance_falling: {
		name: "Off balance",
		text: "The weight is outside what holds it up, and the motion does not save it either. A step does this briefly.",
	},
	fault_bar: {name: "Fault", text: "The frames on which the checks found something wrong. Click to pick it."},
	note_pin: {name: "Note", text: "A note written on these frames."},
	section: {
		name: "Section",
		text: "The frames you have marked. A new note and a pose are about them.",
	},
	clip_end: {name: "End of the clip", text: "Drag it to stretch or squeeze the clip after its last beat."},
	section_edge: {name: "Edge of the section", text: "Drag it to make the motion here come earlier or later."},
	held_point: {name: "Held point", text: "A place between beats that you have moved. Drag it to move it again."},
	past_end: {name: "After the end", text: "This clip has already ended here."},

	// Dividers
	divider: {
		name: "Divider",
		text: "Drag to change the size of the panel. Double-click to put its usual size back.",
	},
	fold: {name: "Fold away", text: "Hides this panel at the edge of the window, or brings it back."},

	// Tabs
	tab_result: {name: "Result", text: "What the AI or your own edit changed, and what the checks say about it."},
	tab_notes: {name: "Notes", text: "What you have written about this clip. The number is how many are not done."},
	tab_faults: {name: "Faults", text: "What the checks found on this clip."},
	tab_changes: {name: "Changes", text: "Which clips differ between this version and the other one, and by how much."},
	tab_balance: {name: "Balance", text: "Whether the body is held up in this clip, and the moments worth a look."},
	tab_model: {
		name: "Model",
		text: "The model itself instead of its clips: measurements of its meshes, textures and skin, and notes about it.",
	},
	tab_info: {name: "Info", text: "Facts about this clip and the files of this model."},

	// Notes
	note_target: {
		name: "Where the note goes",
		text: "The clip and frame showing now, or the section you have marked on the timeline. Without a clip it is the model.",
	},
	clear_section: {name: "Clear section", text: "Forgets the marked frames."},
	note_text: {
		name: "Note",
		text: "Write what is wrong or what you want instead, in your own words. The app adds the clip and the frames.",
		keys: "Ctrl+Enter adds it",
	},
	add_note: {name: "Add note", text: "Keeps the note on this clip and these frames.", keys: "Ctrl+Enter"},
	note_frame: {name: "Go to the note", text: "Shows the frame this note was written on."},
	note_words: {name: "Your note", text: "Click to go to its frame."},
	note_status: {
		name: "Status",
		text: "Open: still to do. In work: somebody is on it. Done: finished.",
	},
	note_version: {name: "Version", text: "The version you were looking at when you wrote this."},
	send_ai: {
		name: "Send to AI",
		text: "Gives this note to the AI, which changes only this clip. It takes a while; the result then waits for you "
			+ "to accept or reject it.",
	},
	send_again: {
		name: "Send again",
		text: "Gives the note to the AI once more, together with what you said was still wrong.",
	},
	ai_working: {name: "The AI is working", text: "How long it has been at it, and what it is doing now."},
	ai_cancel: {name: "Cancel", text: "Stops the AI. The model stays as it was and the note is open again."},
	ai_failed: {name: "It did not work", text: "Why the AI’s last try gave no result. You can send the note again."},
	note_reply: {name: "What was still wrong", text: "What you wrote when you rejected an earlier result."},
	note_edit: {name: "Edit", text: "Changes the note’s words or the frames it is on."},
	note_delete: {name: "Delete", text: "Removes the note for good. It asks once more first."},
	note_delete_confirm: {name: "Confirm delete", text: "Press again to remove the note. It cannot be brought back."},
	use_frame: {name: "Use current frame", text: "Puts the note on the frame showing now."},
	use_section: {name: "Use the section", text: "Puts the note on the frames marked on the timeline."},
	note_save: {name: "Save", text: "Keeps the changed note."},
	note_cancel: {name: "Cancel", text: "Leaves the note as it was."},
	note_done: {name: "Mark done", text: "Says this note needs nothing more."},
	note_open: {name: "Mark open", text: "Says this note still needs work."},

	// Faults, changes, result
	fault_row: {
		name: "Fault",
		text: "Click to pick it: its parts are selected, its frames marked, and the view goes to where it is worst and shows what "
			+ "is wrong. Click again to let go.",
	},
	fault_accepted: {
		name: "Allowed fault",
		text: "The model’s checker config says that this one is fine, for the reason given. Change it in that file.",
	},
	fault_measured: {name: "Measured", text: "What the checks measured here."},
	fault_parts: {name: "On", text: "The parts at fault. They are selected and red in the view."},
	fault_value: {name: "Worst", text: "The measured value where it is farthest past its limit."},
	fault_limit: {name: "Allowed", text: "What the checks let pass, from the model’s checker config or the general limits."},
	fault_past: {name: "Past it", text: "How far the worst value is past what is allowed, and which way."},
	fault_frames: {name: "Frames", text: "The frames the fault is on, which are marked on the timeline, and the worst of them."},
	fault_now: {name: "Now", text: "The value at the frame showing, as it was when the checks ran. Red while it is past the limit."},
	fault_ignore: {
		name: "Ignore",
		text: "Moves this fault to Ignored and stops counting it, in every version of this model. It stays there when its numbers or "
			+ "frames change, and leaves by itself once a check of the current version no longer finds it.",
	},
	fault_unignore: {name: "Unignore", text: "Lists this fault with the others again."},
	faults_ignored: {
		name: "Ignored",
		text: "Faults you ignore, and those the model’s checker config allows. They are not counted. Click to open or close.",
	},
	fault_fix: {
		name: "Fix…",
		text: "Works out a change that removes this fault, tries it out, and shows you what it is. Nothing changes before you press "
			+ "Apply. Needs no AI.",
	},
	fix_apply: {name: "Apply", text: "Makes a new version with this change. It waits for you to accept or reject it."},
	fix_cancel: {name: "Cancel", text: "Closes this and changes nothing."},
	change_row: {name: "Clip", text: "Click to show this clip."},
	removed_row: {name: "Removed clip", text: "Only the other version has this clip. Click to see it side by side."},
	put_back: {
		name: "Put back",
		text: "The AI also changed this clip, which nobody asked for. The app has put it back as it was.",
	},
	remark: {name: "Remark", text: "Something the app noticed while making this result."},

	// Balance
	balance_now: {
		name: "At this frame",
		text: "How the body is held at the frame showing. The distance is to the edge of the area its feet or hands span.",
	},
	balance_measure: {
		name: "Measure",
		text: "Works out the balance of this clip. It takes a few seconds, longer the first time something is held, and changes "
			+ "nothing.",
	},
	balance_measure_all: {
		name: "Measure all clips",
		text: "Works out the balance of every clip that moves the whole body or the legs.",
	},
	balance_show: {name: "Show in the view", text: "Turns Balance on, which draws it on the model and the timeline."},
	balance_finding: {
		name: "Worth a look",
		text: "Click to go to it. A fast move may lean outside its feet on purpose, so judge it by eye.",
	},
	off_balance: {name: "Off balance", text: "The body is not held up for more than a few frames."},
	unsupported: {name: "Nothing holds it", text: "The body is not on the floor but does not move like a jump either."},
	off_arc: {name: "Jump off its arc", text: "In the air the body does not follow the path a thrown thing would."},
	not_measured: {name: "Not measured", text: "The body lies or rolls on the ground here, where balance says nothing."},
	balance_mass: {name: "Weight", text: "How the weight is spread over the body, and how that was worked out."},
	balance_props: {name: "Held things", text: "What the held things weigh beside the body. They were counted while they are held."},
	balance_props_missing: {
		name: "Not weighed",
		text: "Things the clip says are held but that have no prop, so their weight is missing. Add them in Settings.",
	},
	balance_travel: {
		name: "Travel",
		text: "Whether the way the game moves the character during this clip was counted. It changes the balance.",
	},

	// Model
	audit: {
		name: "Audit",
		text: "Measures this version’s meshes, textures and skin in Blender and lists what is wrong with them. It also compares "
			+ "the Blender file with the GLB. Changes nothing.",
	},
	audit_fail: {name: "Must be fixed", text: "Something the game or the skin will suffer from. Click to color the mesh it is on."},
	audit_warn: {name: "Worth a look", text: "It may be meant this way. Click to color the mesh it is on."},
	audit_mesh: {name: "Mesh", text: "One separate piece of the model’s surface. Click to color it in the view."},
	audit_size: {name: "Size", text: "Width, height and depth in meters."},
	audit_triangles: {name: "Triangles", text: "How many triangles the whole model has. Fewer draw faster."},
	audit_bones: {name: "Bones", text: "How many bones there are, and how many of them move the skin."},
	audit_influences: {name: "Bones per point", text: "The most bones that pull on one point of the skin."},
	audit_unweighted: {name: "Loose skin", text: "Points of the skin that no bone moves. They stay behind when the model moves."},
	audit_shapes: {name: "Shape keys", text: "Stored changes of shape, such as closed eyes, by mesh."},
	audit_left_out: {name: "Left out", text: "Meshes in the Blender file that are not part of the model."},
	audit_source: {name: "Measured on", text: "Which file was measured."},
	budget_triangles: {name: "Most triangles", text: "The audit warns when the model has more. Empty means no limit."},
	budget_texture: {name: "Largest texture", text: "The most pixels a texture may have on a side. Empty means no limit."},
	budget_influences: {
		name: "Most bones per point",
		text: "How many bones may pull on one point of the skin. Empty means no limit.",
	},
	test_poses: {name: "Test poses", text: "Poses the audit bends the model into to see how the skin holds. Each turns one bone or more."},

	// Info
	fact_kind: {name: "Kind", text: "Which part of the body this clip moves: all of it, the upper body, the legs or the face."},
	fact_frames: {name: "Frames", text: "The number of the clip’s last frame, counted from 0."},
	fact_length: {name: "Length", text: "How long the clip takes at full speed."},
	fact_loop: {
		name: "Loop",
		text: "Whether the game plays this clip over and over. The events file’s word wins; without it, yes when the clip’s "
			+ "name says so and it ends where it starts.",
	},
	fact_tracks: {name: "Tracks", text: "How many separate movements are stored: each bone’s turn, place and size count as one each."},
	fact_hits: {name: "Hit frames", text: "The frames on which this attack can hit."},
	fact_bones: {name: "Bones keyed", text: "The only bones this clip moves."},
	fact_unmatched: {
		name: "Events with no clip",
		text: "Names in the events file that match no clip of this version, so what it says about them is not used.",
	},
	model_settings: {name: "Model settings…", text: "Changes this model’s name and files, and how far the player stands from it."},

	// Forms
	form_name: {name: "Name", text: "What to call this model in the app."},
	form_glb: {name: "Model file", text: "The file this model came from. The app works on its own copy."},
	form_blend: {
		name: "Blender file",
		text: "The Blender file the model is made in. Edits start from it. Without one they start from the GLB.",
	},
	form_events: {
		name: "Events file",
		text: "Without one the app groups the clips by their names and sees which loop. A JSON file of your own adds when "
			+ "things happen in each: beats, hits, shots and steps.",
	},
	form_checker: {
		name: "Checker config",
		text: "Without one, Run checks looks for sudden jumps in every bone and, in legs it finds by the bones’ names, for "
			+ "feet that slide or sink and knees that bend the wrong way; a walk on the spot is not counted as sliding. A JSON "
			+ "file of your own adds the limits of this character’s joints, such as elbows, wrists and fingers, and everything "
			+ "else the checker can do.",
	},
	form_version_glb: {name: "GLB", text: "The new version’s GLB file. The app copies it; the file itself is never changed."},
	form_source: {
		name: "Model file",
		text: "The full path of the model: a GLB, or an FBX, OBJ or Blender file, which Blender brings in first. The app copies "
			+ "it, never changes it, and fills in the files beside it that share its name.",
	},
	form_physics: {
		name: "Balance config",
		text: "The full path of a file that says more about this character’s weight and feet. Balance works without it.",
	},
	form_label: {name: "Label", text: "A few words to tell this version from the others."},
	form_add: {name: "Add", text: "Copies the files in and opens them."},
	form_save: {name: "Save", text: "Keeps what you typed."},
	form_cancel: {name: "Cancel", text: "Closes this without changing anything."},
	dialog_close: {name: "Close", text: "Closes this window.", keys: "Esc"},

	// Settings
	set_blender: {name: "Blender", text: "The Blender program. The app runs it hidden to make your edits and to measure models."},
	set_checker_dir: {
		name: "Checker folder",
		text: "Run checks uses the animation checker that comes with the app, or the one in the folder you choose here. A model "
			+ "without a checker config of its own is always checked by the one that comes with the app.",
	},
	set_ai_provider: {
		name: "AI",
		text: "The program that works on the notes you send. It has to be one that can run commands and write files by itself.",
	},
	set_ai_program: {name: "Program", text: "Where this AI’s program is. Leave it empty to let the app find it."},
	set_ai_command: {
		name: "Command",
		text: "What the app runs for each note. It fills in {brief} with the file that says what to do, {folder} with the folder to "
			+ "work in, and {model} with the model below. The job is done when the program ends.",
	},
	ai_step: {name: "What it needs", text: "One thing this AI needs before it can work on your notes, and whether it is done."},
	ai_step_run: {
		name: "Sign in",
		text: "Opens a window where you sign in to this program. The app notices by itself when you have.",
	},
	ai_step_switch: {name: "Trust the folder", text: "Lets this AI work in its work folder. It refuses a folder it does not trust."},
	app_version: {name: "Version", text: "Which version of Model Forge is running."},
	ai_steps_show: {name: "Show steps", text: "Shows what this AI needed, for example to sign in with another account."},
	ai_kept: {name: "Where it can write", text: "How well this program is kept inside the work folder."},
	ai_adds: {name: "What it adds", text: "What this program puts into its work by itself, which the app does not control."},
	ai_unproven: {name: "Not tried out yet", text: "It is built from the program’s own documentation. It may need a try or two."},
	ai_sends: {name: "What it sends", text: "What leaves this PC when this program works on a note, and where it goes."},
	set_ai_model: {name: "Model", text: "Which of its models works on your notes."},
	set_ai_effort: {name: "Effort", text: "How long the AI thinks before it answers."},
	set_ai_workspace_root: {
		name: "Work folder",
		text: "The folder the AI works in. It gets copies of what a note needs, never your own files.",
	},
	set_modeling_scripts_dir: {
		name: "Modeling scripts",
		text: "The audit measures with the scripts that come with the app, or with those in the folder you choose here.",
	},
	set_game_dir: {
		name: "Game folder",
		text: "The folder of your game’s project. Send to game writes only inside it.",
	},
	set_eye_height: {name: "Player’s eye height", text: "How high the three player cameras are above the floor."},
	set_default_distance: {name: "Player distance", text: "How far the player cameras stand from a model that has no distance of its own."},
	set_grid: {name: "Floor grid", text: "Shows the lines on the floor. Each square is one meter."},
	set_shade: {name: "Background", text: "How light the background behind the model is."},
	set_hover_delay: {name: "Hover delay", text: "How long the pointer rests on something before its description opens."},
	set_model_distance: {name: "Player distance", text: "How far the player cameras stand from this model."},
	game_glb_to: {
		name: "GLB goes to",
		text: "Where in the game folder the model’s GLB is written. A model added from a GLB inside that folder already has "
			+ "its place, which you can change here. Send to game is off while it is empty.",
	},
	game_events_to: {
		name: "Events file goes to",
		text: "Where in the game folder the events file is written. It can stay empty.",
	},
	game_then_run: {
		name: "Then run",
		text: "A program to start after the files are copied, such as the game’s own bring-in script, with what follows it. It is "
			+ "started directly, not in a command window: a batch file needs “cmd /c .\\name.bat”.",
	},
	game_run_in: {name: "Run it in", text: "The folder the program starts in. Empty means the game folder."},
	props_manage: {name: "Manage props…", text: "Opens the Props tab of Settings, where props are added, placed, changed and removed."},
	prop_new: {name: "Add prop", text: "Opens a form for a new prop, such as a gun or a sword, that this model holds."},
	prop_cancel: {name: "Cancel", text: "Closes the form without adding anything."},
	prop_group: {
		name: "Group",
		text: "What a clip’s events call the thing, such as “sword”. Auto shows a prop while a clip says its group is in that "
			+ "hand, and always when no clip names the group. The left and the right one share a group.",
	},
	prop_row: {name: "Prop", text: "One thing this model holds, with the bone it sits on."},
	prop_change: {name: "Change…", text: "Opens this prop to put it on another bone or in another group. Place moves it on its bone."},
	prop_done: {name: "Done", text: "Closes this prop. Changes are kept already."},
	settings_programs: {name: "Programs", text: "Where the programs and folders are that the app uses."},
	settings_ai: {name: "AI", text: "Which AI works on your notes, and what it may see."},
	settings_view: {name: "View", text: "How the 3D view and the page look."},
	settings_model: {name: "Model", text: "This model’s name, files, player distance, limits and test poses."},
	settings_props: {name: "Props", text: "The things this model holds: add, change and remove them."},
	settings_game: {name: "Send to game", text: "Where this model goes in your game, and what runs after it."},
	path_text: {name: "Path", text: "Choose it with Browse, or type or paste it here."},
	path_browse: {name: "Browse…", text: "Opens a window to choose it from your folders."},
	path_default: {name: "Use default", text: "Goes back to the usual one."},
	path_clear: {name: "Clear", text: "Takes this path away. The file stays where it is."},
	path_found: {name: "Found", text: "There is something at this path."},
	path_missing: {name: "Not found", text: "Nothing is at this path. It may have been moved or renamed."},
	path_first_use: {name: "Made on first use", text: "The app makes this folder when the AI does its first job."},
	step_less: {name: "Less", text: "One step down."},
	step_more: {name: "More", text: "One step up."},
	browse_drive: {name: "Drive", text: "The drive to look on."},
	browse_up: {name: "Up", text: "Goes to the folder this one is in."},
	browse_step: {name: "Folder", text: "Goes to this folder."},
	browse_folder: {name: "Folder", text: "Double-click to open it."},
	browse_file: {name: "File", text: "Click to mark it, or double-click to choose it at once."},
	browse_path: {name: "Path", text: "What will be chosen. You can also paste a path here."},
	browse_name: {name: "File name", text: "The name the file gets in this folder."},
	browse_choose: {name: "Choose", text: "Takes what the box shows."},
	pose_line_add: {name: "Add test pose", text: "Adds a line for one bone of a pose. Lines with the same name make one pose."},
	pose_line_name: {name: "Pose name", text: "What to call the pose. Lines with the same name are done together."},
	pose_line_bone: {name: "Bone", text: "The bone that turns. Type a part of its name to find it."},
	pose_line_turn: {name: "Turn", text: "How far the bone turns about this axis, in degrees."},
	pose_line_remove: {name: "Remove", text: "Takes this line out."},
	poses_open: {name: "Test poses…", text: "Opens Settings, where you choose poses the audit bends the model into."},
	reset_panels: {name: "Panel sizes", text: "Reset puts every panel back to its usual size and opens the folded ones."},
	add_model: {name: "Add your model…", text: "Adds a character of your own, from a GLB, FBX, OBJ or Blender file."},
	setup_open: {name: "Setup…", text: "Shows what the app needs on this PC, whether it is there, and how to put it right."},
	setup_done: {name: "Done", text: "Closes this. You can open it again from Settings and from Help."},
	setup_again: {name: "Check again", text: "Looks at everything once more, for example after you have installed something."},
	setup_sample: {
		name: "Open the sample model",
		text: "Adds a small character that comes with the app, and plays it. You can try everything on it.",
	},
	setup_shortcut: {name: "Make a Desktop shortcut", text: "Puts an icon on your Desktop that starts the app."},
	check_ok: {name: "It is there", text: "Nothing to do here."},
	check_missing: {name: "Needed", text: "Parts of the app do not work until this is put right."},
	check_optional: {name: "Optional", text: "The app works without it. It adds something you may want."},
	set_open_maximized: {
		name: "Open maximized",
		text: "The app’s window fills the screen when it opens. It takes effect the next time you open it.",
	},
	set_hide_user_name: {
		name: "Keep my user name from the AI",
		text: "What the AI reads can leave this PC. While this is on, nothing with your Windows user name in it is given to it. "
			+ "Turned off, the name can be in paths and files the AI gets.",
	},
	help_page: {name: "Help page", text: "Shows this subject."},

	// Right-click menus
	menu_play_clip: {name: "Play", text: "Shows this clip and plays it from the start."},
	menu_note_clip: {name: "Add note on this clip", text: "Shows this clip and puts the cursor in its note field."},
	menu_check_clip: {
		name: "Run checks on this clip",
		text: "Measures only this clip, which is much quicker than all of them.",
	},
	menu_compare_clip: {name: "Compare this clip with another version", text: "Shows this clip side by side with the other version."},
	menu_copy_name: {name: "Copy name", text: "Copies the clip’s name, to paste it somewhere else."},
	menu_note_here: {name: "Add note here", text: "Goes to this frame and puts the cursor in the note field."},
	menu_part_select: {name: "Select", text: "Selects this part and no other."},
	menu_part_add: {name: "Add to selection", text: "Selects this part as well as those already selected."},
	menu_part_below: {
		name: "Select all parts below",
		text: "Selects everything that hangs on it as well, to the tips: on an elbow the forearm, the hand and every finger.",
		keys: "Shift+↓",
	},
	menu_part_above: {
		name: "Select all parts above",
		text: "Selects the rest of the body instead: every part but this one and those below it.",
		keys: "Shift+↑",
	},
	menu_part_note: {name: "Add note about this part", text: "Starts a note about the selected parts at the selected frames."},
	menu_check_part: {name: "Check this part", text: "Lists only the faults of this clip that are on a selected part."},
	menu_prop: {name: "Prop", text: "Shows this prop all the time, or hides it when it shows."},
	menu_note_section: {name: "Add note on the section", text: "Puts the cursor in the note field, for the marked frames."},
	menu_section_start: {name: "Start section here", text: "The marked frames begin at this one."},
	menu_section_end: {name: "End section here", text: "The marked frames end at this one."},
	menu_section_between: {name: "Section between these beats", text: "Marks the frames from the beat before to the beat after."},
	menu_section_before: {name: "Section from the previous beat to this one", text: "Marks the frames that lead up to this beat."},
	menu_retime_from: {name: "Retime from this beat", text: "Turns Retime on and takes hold of the beat before this place."},
	menu_retime_beat: {name: "Retime it", text: "Turns Retime on and takes hold of this beat. Then drag it, or use the arrow keys.", keys: "← →"},
	menu_first_hit: {name: "Go to first hit", text: "Shows the first frame on which this attack can hit."},
	menu_copy_frame: {name: "Copy frame", text: "Copies the clip’s name and this frame’s number."},
	menu_section_finding: {name: "Mark as section", text: "Marks the frames this is about."},
	menu_note_finding: {name: "Add note about this", text: "Starts a note with these words in it."},
	menu_note_model: {
		name: "Add note about the model",
		text: "Starts a note about the model itself, not about a clip.",
	},
	menu_show_mesh: {name: "Show the mesh", text: "Colors the mesh this is about in the view."},
	menu_pick_fault: {name: "Pick it", text: "Selects its parts, marks its frames and shows in the view what is wrong."},
	menu_go: {name: "Go to it", text: "Shows this frame."},
	menu_note_fault: {name: "Add note about this fault", text: "Starts a note with the fault’s own words in it."},
	menu_check_again: {name: "Check this clip again", text: "Measures this clip once more."},
	menu_make_current: {
		name: "Make current",
		text: "Makes the version you are looking at the one that Pose, Retime and the AI work on.",
	},
	menu_compare_this: {name: "Compare with this", text: "Shows this version beside the one you are looking at."},
	menu_rename_label: {name: "Rename label…", text: "Changes the few words after the version’s number."},
	menu_reset_panel: {name: "Reset this panel’s size", text: "Puts this panel back to its usual size."},
};

/** The kinds of clip that move only some bones, in the words of a sentence. */
export const KIND_WORDS = {face: "a face", legs: "a legs", upper_body: "an upper body"};

/** Why a control is off, and what to do about it. Those that need a name or number are functions. */
export const OFF = {
	older_app: "The app behind this window is from before an update. Close this window, wait about 20 seconds, and open "
		+ "Model Forge again.",
	job_runs: "A job is running, and restarting would stop it. Use “Restart when the job is done”.",
	no_model: "No model is open. Add one with “Add model…” in the model picker, or open the sample from Setup.",
	no_sample: "The sample did not come with this copy of the app. Add a model of your own.",
	no_blender: "This needs Blender, which was not found. Open Setup from the “?” at the top to put that right.",
	no_ai: "No AI is chosen. Choose one in Settings, on the “AI” tab.",
	no_game_dir: "Choose your game’s folder first, in Settings on the “Programs” tab.",
	no_clips: "This model has no animations.",
	no_clip: "No clip is selected. Click one in the list on the left.",
	clip_missing: "This version does not have the clip you are looking at. Pick a clip from the list.",
	/** `control` is the control's name, `version` the one in view and `current` the current one. */
	other_version: (control, version, current) => (
		`${control} is off: you are looking at version ${version}. ${control} works on the current version (version `
		+ `${current}). Switch to that one in the version picker, or press “Make current” beside it to work on this one.`
	),
	ai_working: "The AI is working on this model. Wait until it is done, or cancel it on its note.",
	edit_working: "A change you made is being applied. Wait until it is done, or cancel it above the timeline.",
	result_waits: (version) => (
		`A result (version ${version}) waits for your decision. Press Accept or Reject in the green bar at the top first.`
	),
	busy: "This has just been pressed and is still being done.",
	model_file_stays: "A model keeps the file it came from. For a newer file, use Add version… or Check for new file.",
	no_bones: "The model is still loading, or it has no bones.",
	no_glb_target: "Choose where the GLB goes first.",
	path_empty: "It is the usual one already, or empty.",
	no_file: "Choose a file first.",
	no_folder: "Choose a folder first.",
	no_parent: "There is nothing above this folder to go to.",
	prop_form_open: "The form is open below.",
	blend_of_glb: "This goes only with a GLB. For this kind of file the app makes the Blender file itself.",
	not_placed: "It is where it was when you pressed Place.",
	/** `bone` is the prop's bone, and `version` the version in view. */
	prop_without_bone: (bone, version) => (
		`Version ${version} has no bone called ${bone}. Put the prop on another one with “Change…” under “Manage props…”.`
	),
	prop_needs_name: "Give the prop a name first.",
	prop_needs_file: "Choose the prop’s file first.",
	prop_needs_bone: "Choose what it is attached to first.",
	pose_line_open: "Fill in the name and the bone of the line you started first.",
	job_running: "Something is still being done with this model. Wait until it is finished.",
	measuring: "This is being measured right now. Wait until it is finished.",
	no_game_target: "The app does not know where this model goes in the game. It knows by itself only for one added from "
		+ "a GLB inside your game’s folder. Fill in “GLB goes to” in Settings, on the “Send to game” tab.",
	/** `file` is the name of the file the model was made from. */
	imported: (file) => (
		`This model was made from ${file}, which the app cannot look at again. Add the changed file as a new model.`
	),
	not_a_mesh: "This is not about one mesh.",
	note_on_model: "This note is about the model, so it has no frame to go to.",
	one_version: "There is only one version, so there is nothing to compare it with. Add another with “Add version…”.",
	no_section: "No frames are marked. Hold Shift and drag along the timeline to mark some.",
	note_empty: "The note is empty. Write something in the field above.",
	note_done: "This note is done. Mark it open to send it.",
	already_done: "This note is already done.",
	already_open: "This note is already open.",
	note_whole_clip: "This note is about the whole clip, so it has no frame to go to.",
	no_fault: "No fault is picked. Click one in the Faults tab or on the timeline.",
	fix_working: "The change is still being worked out.",
	fix_failed: "There is nothing to apply.",
	no_part: "No part is selected. Click one on the model, or in the Parts list on the left.",
	no_selection: "Nothing is selected.",
	not_posed: "These parts have not been changed.",
	uneven_scale: "These parts cannot turn as one: what they hang on is scaled more one way than another. Move them, or turn "
		+ "one part at a time.",
	/** `parts` are the names the version in view does not have, and `version` is its number. */
	not_in_version: (parts, version) => (
		`Version ${version} does not have ${parts.slice(0, 3).join(", ")}. Select parts of the model on the right.`
	),
	none_below: "Nothing more hangs below.",
	none_above: "There is no other part: everything else hangs below.",
	nothing_done: "There is nothing to undo.",
	nothing_undone: "There is nothing to bring back.",
	nothing_changed: "Nothing has been changed yet.",
	loading: "The model is still loading.",
	pose_waits: "You have a pose that is not applied yet. Apply or discard it first.",
	retime_waits: "You have a new timing that is not applied yet. Apply or discard it first.",
	/** `clip` is the clip's name, `kind` its kind in words, `parts` the names that are not part of it. */
	outside_kind: (clip, kind, parts) => (
		`${clip} is ${kind} clip, and ${parts.slice(0, 3).join(", ")} ${parts.length === 1 ? "is" : "are"} not part of it. `
		+ "Select parts it moves, or pick another clip."
	),
	no_hit: "This clip has no frame on which it can hit.",
	no_beat: "There is no beat before this place that can be moved.",
	first_beat: "The first frame of a clip always stays where it is.",
	is_current: "This is already the current version.",
	is_pending: "This version still waits for your decision. Accept it in the green bar to make it current.",
	is_shown: "This is the version you are looking at.",
};
