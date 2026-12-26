"""How far along something is, as a percentage. Pure maths, no database.

Neither the planner nor Magic Hour reports progress, so this is an estimate made of two
facts: how many steps are finished, and how long the current one has run against how long it
usually takes. A step that runs long slows the number down; only finishing completes it.
"""

import math
from collections.abc import Sequence
from statistics import median

# Seconds, until this computer has runs of its own to learn from.
PLANNING_STEPS = {"route": 3.0, "brief": 8.0, "plan": 12.0}
JOB_SECONDS = {"ANCHOR": 15.0, "STILL": 20.0, "DRAFT": 90.0, "FINAL": 120.0, "REMAKE": 120.0}


def usual(recent: Sequence[float], guess: float) -> float:
    """The middle of the recent times, so one very slow run doesn't skew it."""
    return max(median(recent), 0.1) if recent else guess


def share_done(elapsed: float, typical: float) -> float:
    """How much of one step is over: 0 at the start, about 0.8 when it usually ends, never 1."""
    return 1 - math.exp(-1.6 * max(elapsed, 0.0) / typical)


def percent(steps: Sequence[float], done: int, elapsed: float) -> int:
    """`steps` are typical durations in order; `done` of them are finished, and the next one
    has run for `elapsed` seconds. At most 99 until every step is finished."""
    if done >= len(steps):
        return 100
    over = sum(steps[:done]) + steps[done] * share_done(elapsed, steps[done])
    return min(99, math.floor(100 * over / sum(steps)))
