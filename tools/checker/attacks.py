"""What can hit, with which part, and which clips make up one attack. Read from the events file and config.

Events fields used: a hit event's `hand`; a clip's `contact_damage` (`parts`, `group`); the joins
(`join_from`, `entry`, `from_clip`); and `travel` (`start`, `end`) or `travel_start` / `travel_end` events.
"""
import numpy as np


def windows(character, name):
    """Every hit window of a clip, earliest first, each with its part and where the part was named."""
    rules = character.config["tell"]
    listed = character.info(name).get("events", [])
    closers = {start: stop for start, stop in character.config["windows"]}
    out, used = [], {}
    for event in sorted(listed, key=lambda e: e["frame"]):
        if event["event"] not in rules["hits"]:
            continue
        stop = closers.get(event["event"])
        ends = sorted(e["frame"] for e in listed if e["event"] == stop) if stop else []
        number = used.get(event["event"], 0)
        used[event["event"]] = number + 1
        end = ends[number] if number < len(ends) else (character.info(name).get("last_frame", event["frame"])
                                                       if stop else event["frame"])
        kind, bones, source = part_of(character, name, event)
        out.append({"event": event["event"], "start": event["frame"], "end": end, "kind": kind,
                    "bones": bones, "source": source})
    # Of two windows opening together, the one that says what hits comes first.
    return sorted(out, key=lambda w: (w["start"], w["kind"] == "unnamed"))


def part_of(character, name, event):
    """(kind, bones, where it was read) for one hit event; kind 'unnamed' when nothing names a part."""
    rules = character.config["tell"]
    default = rules["hits"][event["event"]]
    if default.get("kind") in ("gun", "stream"):
        return default["kind"], [], "the shot itself"
    if "hand" in event and default.get("part"):
        return default["kind"], [default["part"].replace("{hand}", event["hand"])], "the event's hand"
    contact = character.info(name).get("contact_damage") or {}
    if contact.get("parts"):
        bones = list(contact["parts"])
        return kind_of(character, bones), bones, "events contact_damage.parts"
    mine = rules.get("clip_parts", {}).get(name)
    if mine:
        return kind_of(character, mine["parts"]), list(mine["parts"]), "config clip_parts"
    if default.get("part"):
        return default["kind"], [default["part"].replace("{hand}", event.get("hand", "R"))], "config, by event name"
    return "unnamed", [], "nowhere"


def kind_of(character, bones):
    """The limb all these bones belong to, by the config's limb roots; 'body' when they span more."""
    glb, limbs = character.glb, character.config["tell"]["limbs"]
    roots = {root: kind for kind, names in limbs.items() for root in names}
    found = set()
    for bone in bones:
        node = glb.index.get(bone)
        while node is not None and node >= 0 and glb.names[node] not in roots:
            node = glb.parent[node]
        found.add(glb.names[node] if node is not None and node >= 0 else None)
    if len(found) == 1 and None not in found:
        return roots[found.pop()]
    return "body"


def parse_frame(value, name):
    """'clip 16' or a bare frame number as (clip, frame)."""
    if isinstance(value, str):
        clip, _, frame = value.rpartition(" ")
        return clip or name, float(frame)
    return name, float(value)


def follows(character, name):
    """(clip, frame) this clip is entered from, by the events' joins; the frame is that clip's last if unsaid."""
    info = character.info(name)
    for key in ("join_from", "entry"):
        text = info.get(key)
        if text:
            clip, _, frame = text.replace("@", "/").partition("/")
            if clip.strip() in character.clips and frame.strip():
                return clip.strip(), float(frame)
    before = info.get("from_clip")
    if before in character.clips and before != name:
        return before, float(character.info(before).get("last_frame", 0))
    return None


def carries_on(character, before, frame, after):
    """Whether a window is still open where one clip hands over and the next opens already hitting."""
    open_there = any(w["start"] <= frame <= w["end"] and w["end"] > w["start"] for w in windows(character, before))
    return open_there and any(w["start"] == 0 for w in windows(character, after))


def attack(character, name):
    """The clips making up this clip's attack: ([(clip, start frame in the attack)], label, how known)."""
    group = (character.info(name).get("contact_damage") or {}).get("group")
    if group:
        members = [n for n, c in character.clips.items() if (c.get("contact_damage") or {}).get("group") == group]
        label, how = group, "events contact_damage.group"
    else:
        listed = next(((label, clips) for label, clips in character.config["tell"].get("attack_chains", {}).items()
                       if name in clips), None)
        if listed:
            label, members, how = listed[0], [n for n in listed[1] if n in character.clips], "config attack_chains"
        else:
            members, label, how = continuity(character, name), None, "a window held open across the joins"
    offsets = {}

    def offset(member, seen=()):
        """Frames from the start of the attack to the start of one member."""
        if member not in offsets:
            before = follows(character, member)
            linked = before and before[0] in members and before[0] != member and before[0] not in seen
            offsets[member] = offset(before[0], seen + (member,)) + before[1] if linked else 0.0
        return offsets[member]

    ordered = sorted(members, key=offset)
    chain = [(member, offset(member)) for member in ordered]
    return chain, label or ordered[0], how


def continuity(character, name):
    """Clips tied to this one by windows that stay open across a join, when nothing names the attack."""
    links = {}
    for clip in character.clips:
        before = follows(character, clip)
        if before and before[0] != clip and carries_on(character, before[0], before[1], clip):
            links.setdefault(clip, set()).add(before[0])
            links.setdefault(before[0], set()).add(clip)
    found, todo = {name}, [name]
    while todo:
        for other in links.get(todo.pop(), ()):
            if other not in found:
                found.add(other)
                todo.append(other)
    return list(found)


def travel_span(character, chain, name):
    """(first, last) frame of the attack in which the game carries the character for one clip, or None.

    The clip's own `travel` field says it. What it does not say is taken from the other clips of the
    attack, and only then from the travel_start and travel_end events.
    """
    offsets = dict(chain)
    span = []
    for key, event_name, widest in (("start", "travel_start", min), ("end", "travel_end", max)):
        for members in ([name], [member for member, _ in chain]):
            found = []
            for member in members:
                value = (character.info(member).get("travel") or {}).get(key)
                if value is not None:
                    clip, frame = parse_frame(value, member)
                    if clip in offsets:
                        found.append(offsets[clip] + frame)
            if found:
                break
        else:
            found = [offset + event["frame"] for member, offset in chain
                     for event in character.info(member).get("events", []) if event["event"] == event_name]
        span.append(widest(found) if found else None)
    if span == [None, None]:
        return None
    return (0.0 if span[0] is None else span[0]), (float("inf") if span[1] is None else span[1])


def advance(clip, bones, first, last):
    """How far toward the front the named bones get, in metres, between two frames of a clip."""
    forward = np.array(clip.character.config["forward"], float)
    mask = (clip.frames >= first - 1e-6) & (clip.frames <= last + 1e-6)
    if not mask.any():
        return 0.0
    along = np.mean([clip.point(bone)[mask] @ forward for bone in bones], axis=0)
    return float((along - along[0]).max())
