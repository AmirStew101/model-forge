"""How the centre of mass moves, and the floor point the ground has to push at for it to move like that."""
import numpy as np

# Where the body presses on the floor with less than this share of its weight, the point says nothing.
LEAST_PRESS = 0.2


def motion(com: np.ndarray, seconds: np.ndarray, breaks: np.ndarray, window: float) -> tuple[np.ndarray, np.ndarray]:
    """Speed and acceleration at every sample, from a parabola fitted to the samples within half a window of it.

    A fit never reaches over a sample in breaks, where the motion starts anew: a take-off, a landing, or something
    taken in hand. Not a number where a stretch has too few samples to say.
    """
    speed, acceleration = np.full(com.shape, np.nan), np.full(com.shape, np.nan)
    starts = [0, *np.flatnonzero(breaks[1:]) + 1, len(com)]
    for first, last in zip(starts[:-1], starts[1:]):
        for i in range(first, last):
            near = first + np.flatnonzero(np.abs(seconds[first:last] - seconds[i]) <= window / 2 + 1e-9)
            if len(near) < 4:
                continue
            time = seconds[near] - seconds[i]
            fitted = np.linalg.lstsq(np.stack([np.ones(len(near)), time, time * time / 2], axis=1), com[near], rcond=None)[0]
            speed[i], acceleration[i] = fitted[1], fitted[2]
    return speed, acceleration


def looped(com: np.ndarray, seconds: np.ndarray, breaks: np.ndarray, window: float) -> tuple[np.ndarray, np.ndarray]:
    """The same for a clip that runs into its own start: the fit goes on over the join.

    One turn of the clip moves the character by the way from its first sample to its last.
    """
    turn, length = com[-1] - com[0], seconds[-1] - seconds[0]
    before, after = com[:-1] - turn, com[1:] + turn
    path = np.concatenate([before, com, after])
    time = np.concatenate([seconds[:-1] - length, seconds, seconds[1:] + length])
    cuts = np.concatenate([breaks[:-1], breaks, breaks[1:]])
    mine = slice(len(before), len(before) + len(com))
    speed, acceleration = motion(path, time, cuts, window)
    return speed[mine], acceleration[mine]


def pressure_points(com: np.ndarray, acceleration: np.ndarray, floor: float, gravity: float) -> np.ndarray:
    """The centre of pressure that the motion needs, on the floor plan.

    The ground's push is the body's mass times (acceleration + gravity upward), and a push that is not to tip the body
    goes through its centre of mass. Followed down from there to the floor, that line lands height * a / (a_up + g)
    behind the way the body accelerates. The body's own turning is not counted.
    """
    press = acceleration[:, 1] + gravity
    height = com[:, 1] - floor
    press = np.where(press > LEAST_PRESS * gravity, press, np.nan)
    return com[:, [0, 2]] - acceleration[:, [0, 2]] * (height / press)[:, None]
