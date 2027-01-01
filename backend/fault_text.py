"""Read a fault of the animation checker from its sentence: what it measures, in which unit, and the parts at fault.

Every copy of the checker writes the same sentences, and an older one says nothing more, so nothing here needs more. Each
form of sentence tells where in it bones are named: some of its other words, such as "foot" or "twist", may be a bone's
name as well. A sentence of no known form is searched whole.
"""
import re
from dataclasses import dataclass
from typing import Any

NUMBER = r"-?(?:\d+\.?\d*(?:e[+-]?\d+)?|inf|nan)"
# What a bone's name may hold beside letters, digits and "_", when another letter or digit follows.
JOINERS = r"[.:|\-]"
LOOSE_NUMBER = re.compile(rf"(?<![\w.])f?{NUMBER}(?!\w)")
FRAME = re.compile(rf"(?:at|from) f({NUMBER})")
# In each form `names` and `more` are where the bones are, `what` is the measure, `unit` its unit, and `subject` what else
# tells one fault from another. `hand` is the letter of the hand that holds a gun.
FORMS = {
    "limit": [
        rf"(?P<what>[a-z_]+) (?P<names>.+?) {NUMBER}(?P<unit>°| mm|) at f",
        rf"(?P<names>.+) (?P<what>slid) {NUMBER}(?P<unit> mm) off its joint",
    ],
    "hinge": [
        rf"(?P<what>bend) of (?P<names>.+?) {NUMBER}(?P<unit>°) at f",
        rf"knee (?P<names>.+?) points {NUMBER}(?P<unit>°) (?P<what>off its foot)",
    ],
    "floor": [
        rf"(?P<what>skin) {NUMBER}(?P<unit> m) under the floor at f{NUMBER}, on (?P<names>.+?) \(limit [^)]*\)(?:, bones (?P<more>.+))?",
        rf"(?P<what>bone) (?P<names>.+?) {NUMBER}(?P<unit> m) under the floor",
        rf"body (?P<what>floats) {NUMBER}(?P<unit> m)",
    ],
    "slide": [rf"foot (?P<names>.+?) (?P<what>creep|drag)s {NUMBER}(?P<unit> m) on the floor"],
    "pop": [
        rf"(?P<names>.+?) (?P<what>turns|moves) {NUMBER}(?P<unit>°| m) in one frame",
        rf"(?P<names>.+?) (?P<what>jumps) {NUMBER}(?P<unit>°) in the frame",
    ],
    "aim": [
        rf"(?P<subject>(?P<hand>[LR]) .+?) (?P<what>aim)s {NUMBER}(?P<unit>°)",
        rf"(?P<subject>(?P<hand>[LR]) .+?) sweep barrel {NUMBER}(?P<unit>°)",
        rf"(?P<subject>(?P<hand>[LR]) .+?) (?:hits the floor|barrel passes) {NUMBER}(?P<unit> m)",
        r"(?P<subject>(?P<hand>[LR]) .+?) barrel does not point",
    ],
    "roll": [rf"(?P<subject>(?P<hand>[LR]) .+?) (?P<what>roll)ed {NUMBER}(?P<unit>°)"],
    "jaw": [
        rf"(?P<names>jaw) (?P<what>opening) {NUMBER}(?P<unit>°)",
        rf"(?P<names>jaw) (?P<what>turns) {NUMBER}(?P<unit>°)",
        rf"(?P<names>jaw) (?P<what>not shut) at [a-z ]+: open {NUMBER}(?P<unit>°)",
    ],
    "tell": [
        rf"(?P<names>.+?) already (?P<what>striking) {NUMBER}(?P<unit> s)",
        rf"(?P<what>tell) {NUMBER}(?P<unit> s) for .*?from clip start(?:; (?P<names>.+?) first moves f)?",
        rf"attack '(?P<subject>.+?)' (?P<what>warns) {NUMBER}(?P<unit> s)",
        r"(?P<what>body window)",
    ],
    "kind": [
        r"\d+ channels with a (?P<what>single key), e\.g\. (?P<names>.+)\.(?:rotation|translation|scale|weights)$",
        r"\S+ clip (?P<what>leaves|keys) \d+ .*?, e\.g\. (?P<names>.+)$",
    ],
    "events": [
        rf"(?P<subject>.+?) at f{NUMBER} is (?P<what>outside)",
        r"animation ends at .* (?P<what>last frame)",
        r"(?P<what>window) (?P<subject>\S+)",
        r"(?P<what>contact_damage) names '(?P<subject>.+?)'",
        rf"(?P<subject>.+?) at f{NUMBER}: (?P<hand>[LR]) hand (?P<what>shows)",
        r"(?P<what>no entry)",
    ],
    "through": [rf"(?P<subject>(?P<names>.+?) and (?P<more>.+?)) {NUMBER} cm into each other"],
}
READ = {check: [re.compile(form) for form in forms] for check, forms in FORMS.items()}
SEAM = re.compile(
    rf"(?P<what>.+?) f(?P<frame>{NUMBER}) vs (?P<other>.+?) f(?P<other_frame>{NUMBER}): (?P<turned>{NUMBER})° \((?P<names>.+?)\), "
    rf"(?P<moved>{NUMBER}) m \((?P<more>.+?)\) \(limit (?P<most_turned>{NUMBER})°, (?P<most_moved>{NUMBER}) m\)"
)
NO_CLIP = re.compile(r"(?P<what>.+?) needs clip (?P<other>.+?), which is not in the file")
# Measures whose limit is the least that is allowed, and the one whose limit goes both ways.
AT_LEAST = (("tell", "tell"), ("tell", "striking"), ("tell", "warns"), ("tell", "body window"), ("floor", "skin"))
BOTH_WAYS = (("jaw", "not shut"),)
# What is measured in metres whatever its sentence says.
IN_METRES = ("through",)
# In brackets stand limits, frames, examples and the place a shot is to go to, and none of them is an amount.
BRACKETS = re.compile(r"\([^()]*\)")
STRETCH = re.compile(rf"f({NUMBER})-({NUMBER})")
OUTSIDE = re.compile(rf" at f({NUMBER}) is outside ({NUMBER})\.\.({NUMBER})")
WRONG_END = re.compile(rf"animation ends at f({NUMBER}) but events say last frame ({NUMBER})")
SHOTS_OFF = re.compile(r"\((\d+) shot frames off")
ROLLED_ON = re.compile(r"; frames ([\d.,]+)\)")


@dataclass
class Reading:
    """What a fault's sentence says: the measure, its unit, the bones, and the words that make it the same fault again."""

    what: str
    unit: str
    parts: list[str]
    subject: str
    # The value and the limit that count, where the sentence has two of each.
    value: float | None = None
    limit: str | None = None


@dataclass
class Seam:
    """The two poses that a fault about a join or a loop compares."""

    what: str
    frame: float
    other: str
    other_frame: float


def read_fault(check: str, text: str, bones: list[str]) -> Reading:
    """Read a fault's sentence; `bones` are the names the model has."""
    if check in ("join", "loop"):
        return read_seam_words(text, bones)
    for form in READ.get(check, []):
        found = form.match(text)
        if found is None:
            continue
        given = found.groupdict()
        named = " , ".join(given[key] for key in ("names", "more") if given.get(key))
        parts = bones_in(named, bones)
        if given.get("hand"):
            parts = [name for name in (f"hand.{given['hand']}",) if name in bones]
        unit = "m" if check in IN_METRES else (given.get("unit") or "").strip()
        # Which bones are named as examples, or lie under the floor too, can change with the numbers alone.
        subject = given.get("subject") or ("" if check == "kind" or given.get("what") == "skin" else "+".join(parts))
        if given.get("what") == "shows":
            # One shot can take both hands, and each is a fault of its own.
            subject = f"{subject} {given['hand']}"
        return Reading(given.get("what") or check, unit, parts, subject)
    parts = bones_in(text, bones)
    return Reading(LOOSE_NUMBER.sub("#", text.partition("(limit")[0]).strip(), "", parts, "+".join(parts))


def read_seam_words(text: str, bones: list[str]) -> Reading:
    """Read a fault about a join or a loop. Its bones are those that are past their limit, the turned one first."""
    found = SEAM.match(text)
    if found is None:
        missing = NO_CLIP.match(text)
        return Reading(missing["what"], "", [], missing["other"]) if missing else Reading(text, "", bones_in(text, bones), "")
    past = [found[key] for key, value, most in (("names", "turned", "most_turned"), ("more", "moved", "most_moved"))
            if float(found[value]) > float(found[most])]
    reading = Reading(found["what"], "°", bones_in(" , ".join(past), bones), found["other"])
    if float(found["turned"]) <= float(found["most_turned"]):
        reading.unit, reading.value, reading.limit = "m", float(found["moved"]), found["most_moved"]
    return reading


def read_seam(text: str) -> Seam | None:
    """The two poses a join or a loop compares, or None when the sentence has none."""
    found = SEAM.match(text)
    if found is None:
        return None
    return Seam(found["what"], float(found["frame"]), found["other"], float(found["other_frame"]))


def read_amounts(check: str, text: str) -> tuple[str, list[tuple[float, float]]]:
    """A fault's sentence without its numbers, and every amount it says with the step it is rounded to. A frame is none."""
    amounts: list[tuple[float, float]] = []
    if check == "events":
        # Its numbers are all frames. What can grow is how far an event, or the last frame that was written down, is off.
        outside, wrong_end = OUTSIDE.search(text), WRONG_END.match(text)
        if outside:
            frame, first, last = map(float, outside.groups())
            amounts.append((max(first - frame, frame - last), 0.0))
        elif wrong_end:
            amounts.append((abs(float(wrong_end[1]) - float(wrong_end[2])), 0.0))
        return LOOSE_NUMBER.sub("#", text.replace("..", " .. ")), amounts

    def take(found: re.Match[str]) -> str:
        """Keep a number that is no frame, and leave a mark in its place."""
        if not found[0].startswith("f"):
            decimals = found[0].partition(".")[2]
            amounts.append((float(found[0]), 10.0 ** -len(decimals) if decimals else 0.0))
        return "#"

    # The bones after these words are examples, or those of the skin under the floor, which the fault's parts hold.
    words = text.partition(", e.g. ")[0].partition(", bones ")[0]
    return LOOSE_NUMBER.sub(take, STRETCH.sub("f#", BRACKETS.sub("", words))), amounts


def listed_frames(text: str) -> float:
    """How many frames the stretches or the shots in a fault's sentence come to. It lists only the first few stretches."""
    shots, rolled = SHOTS_OFF.search(text), ROLLED_ON.search(text)
    if shots:
        return float(shots[1])
    if rolled:
        return rolled[1].count(",") + 1
    return sum(float(last) - float(first) + 1 for first, last in STRETCH.findall(text))


def bones_in(text: str, bones: list[str]) -> list[str]:
    """The bones a text names, in the order it names them. A name counts only whole, and a longer one before a shorter."""
    found: list[tuple[int, str]] = []
    for name in sorted(set(bones), key=len, reverse=True):
        if name not in text:
            continue
        whole = re.compile(rf"(?<!\w)(?<!\w{JOINERS}){re.escape(name)}(?!\w)(?!{JOINERS}\w)")
        found += [(match.start(), name) for match in whole.finditer(text)]
        # What has been read is blanked, so that no part of it is taken for another name.
        text = whole.sub(lambda match: "\0" * len(match[0]), text)
    return list(dict.fromkeys(name for _place, name in sorted(found)))


def allowed_range(check: str, what: str, limit: Any) -> list[float | None] | None:
    """A limit as [lowest, highest], with None where there is no end; None when it says no numbers."""
    if limit is None:
        return None
    text = str(limit).strip()
    numbers = [float(number) for number in re.findall(NUMBER, text.replace("..", " .. "))]
    if not numbers:
        return None
    if len(numbers) == 2 and ".." in text:
        return numbers
    if text.startswith(">"):
        return [numbers[0], None]
    if text.startswith("<") or ".." in text:
        return [None, numbers[0]]
    if (check, what) in AT_LEAST:
        return [numbers[0], None]
    if (check, what) in BOTH_WAYS:
        return [-numbers[0], numbers[0]]
    return [None, numbers[0]]


def frame_in(text: str) -> float | None:
    """The frame a sentence is about, for a fault whose report has none."""
    found = FRAME.search(text)
    return float(found[1]) if found else None
