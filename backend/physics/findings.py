"""The few things worth a look, in plain words."""
from typing import Any

import numpy as np

from backend.physics.flight import Flight

ON_PURPOSE = "a fast move can lean outside its feet on purpose, so judge it by eye."
MOVING_MPS = 0.2
# Stretches on the ground with shorter gaps between them are told as one.
JOIN_FRAMES = 6

Span = tuple[int, int]


def finding(kind: str, frames: np.ndarray, span: Span, text: str, value: float | None, limit: float | None) -> dict[str, Any]:
    """One finding in the app's form."""
    out: dict[str, Any] = {"kind": kind, "frames": [tidy(frames[span[0]]), tidy(frames[span[1]])], "text": text}
    if value is not None:
        out.update(value=round(value, 3), limit=limit)
    return out


def tidy(frame: float) -> float:
    """A frame as a whole number when it is one."""
    return int(frame) if float(frame).is_integer() else round(float(frame), 3)


def runs(mask: np.ndarray) -> list[Span]:
    """The first and last sample of every unbroken stretch."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(mask, int), [0]])))
    return [(int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2])]


def off_balance(
    frames: np.ndarray,
    margins: np.ndarray,
    dynamic: np.ndarray,
    away: np.ndarray,
    speed: np.ndarray,
    limits: dict[str, float],
) -> list[dict[str, Any]]:
    """Stretches where the character is well outside its feet and its motion does not account for it.

    Both margins have to be out. The centre of mass alone is out in every step, where the next foot catches it. The
    pressure point alone is out in every sudden stop over planted feet, which nobody sees as a loss of balance.
    """
    out = []
    # The smaller of the two overhangs; a sample where either is not known is not judged.
    kept = np.nan_to_num(np.maximum(margins, dynamic), nan=1.0)
    for first, last in runs(kept < -limits["off_balance_m"]):
        if frames[last] - frames[first] < limits["off_balance_frames"] - 1e-6:
            continue
        worst = first + int(kept[first:last + 1].argmin())
        fastest = float(speed[first:last + 1].max())
        text = (f"Off balance toward the {side(away[worst])}: the weight is {-kept[worst] * 100:.0f} cm or more outside "
                "what it stands on, and the way it moves does not make up for it. ")
        if fastest > MOVING_MPS:
            text += f"It moves at up to {fastest:.1f} m/s here: {ON_PURPOSE}"
        else:
            text += "It hardly moves here, so a real body would fall that way."
        out.append(finding("off_balance", frames, (first, last), text, -float(kept[worst]), limits["off_balance_m"]))
    return out


def unsupported(frames: np.ndarray, spans: list[Span], height: np.ndarray, limits: dict[str, float]) -> list[dict[str, Any]]:
    """Stretches where nothing touches the floor but the character does not leave it either."""
    out = []
    for first, last in spans:
        if frames[last] - frames[first] < limits["unsupported_frames"] - 1e-6:
            continue
        gap = float(height[first:last + 1].max())
        text = f"Nothing touches the floor, but it is only {gap * 100:.1f} cm below: held up by nothing, and not a jump."
        out.append(finding("unsupported", frames, (first, last), text, gap, limits["contact_m"]))
    return out


def off_the_arc(
    frames: np.ndarray,
    flights: list[Flight],
    limits: dict[str, float],
    approximate: bool,
) -> list[dict[str, Any]]:
    """Flights that do not follow the arc gravity gives."""
    out = []
    for flight in flights:
        if flight.deviation <= limits["flight_deviation_m"]:
            continue
        sideways = float(np.hypot(flight.away[0], flight.away[2]))
        where = ("above" if flight.away[1] > 0 else "below") if abs(flight.away[1]) >= sideways else "to the side of"
        text = (f"In the air the centre of mass is up to {flight.deviation * 100:.0f} cm {where} the arc gravity gives, "
                f"at frame {tidy(frames[flight.worst]):g}. A game jump can be stylised, so judge it by eye.")
        if approximate:
            text += " The events file gives the game's travel only in words, so the sideways part is a guess."
        span = (flight.first, flight.last)
        out.append(finding("off_arc", frames, span, text, flight.deviation, limits["flight_deviation_m"]))
    return out


def on_the_ground(frames: np.ndarray, spans: list[Span], parts: list[str]) -> list[dict[str, Any]]:
    """Stretches where the body itself lies or rolls on the floor, which this method does not measure."""
    joined: list[Span] = []
    for first, last in spans:
        if joined and frames[first] - frames[joined[-1][1]] <= JOIN_FRAMES:
            joined[-1] = (joined[-1][0], last)
        else:
            joined.append((first, last))
    out = []
    for first, last in joined:
        touching = sorted({part for part in parts[first:last + 1] if part})
        text = f"Not measured: the body is on the ground ({', '.join(touching[:3])})."
        out.append(finding("not_measured", frames, (first, last), text, None, None))
    return out


def side(away: np.ndarray) -> str:
    """A way over the floor in words, from the character's own point of view."""
    left, front = float(away[0]), float(away[1])
    words = []
    if abs(front) > abs(left) / 2:
        words.append("front" if front > 0 else "back")
    if abs(left) > abs(front) / 2:
        words.append("left" if left > 0 else "right")
    return " ".join(words)
