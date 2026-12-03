"""Turn "what performs" into "what gets posted and what gets clipped", weekly.

The performance loop (performance.py) ranks creators by how far their posts beat the platform median. Steering acts
on that ranking in two places, with guardrails so a lucky streak can't take over the feed:

POSTING - every creator gets a daily cap by tier; winners are also capped as a group, so a fixed share of the feed
always goes to creators that are still being learned about (that is how the next winner is found).

CLIPPING - each source creator has a "views needed before we clip a video" threshold. A winner's threshold is lowered
(more of their videos qualify), a laggard's is raised. Changes are slow (<= 25% a week), bounded relative to the
original value, ignore weak signals, and never lower a threshold while that creator already has a backlog of
ready clips: supply is not the bottleneck there.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_N = 10                       # posts before a creator is judged at all
WINNER, STRONG, LAGGARD = 0.7, 1.5, -0.1
CREATOR_CAPS = {"strong": 7, "winner": 6, "laggard": 2}   # others keep the default cap
GROUP_CAPS = {"winners": 20, "proven": 35}                 # of ~50 posts a day: >= 30% always explores
SLOPE, F_MIN, F_MAX = 0.7, 0.4, 2.0                        # threshold factor = exp(-SLOPE * lift), bounded
STEP_DOWN, STEP_UP = 0.8, 1.25                             # at most 20% down / 25% up per run
DEAD_ZONE = 0.15                                           # |lift| below this: no real signal, leave it alone
ABS_FLOOR = 20_000


def shrunk_lift(lifts: list[float], k: int = 8) -> float:
    """Mean log-lift shrunk toward 0 by n/(n+k): a creator with one viral post can't look like a star."""
    n = len(lifts)
    return (sum(lifts) / n) * n / (n + k) if n else 0.0


def tier(n: int, shrunk: float) -> str:
    if n < MIN_N:
        return "explore"
    if shrunk >= STRONG:
        return "strong"
    if shrunk >= WINNER:
        return "winner"
    if shrunk <= LAGGARD:
        return "laggard"
    return "established"


def groups_of(t: str) -> list[str]:
    return {"strong": ["winners", "proven"], "winner": ["winners", "proven"],
            "established": ["proven"], "laggard": ["proven"]}.get(t, [])


@dataclass
class Change:
    new: int
    wanted_factor: float


def next_threshold(current: float, base: float, n: int, shrunk: float, backlog: int = 0, daily_cap: int = 4,
                   backlog_x: int = 2) -> Change | None:
    """The creator's next clipping threshold, or None to leave it alone."""
    if n < MIN_N or abs(shrunk) < DEAD_ZONE or current <= 0 or base <= 0:
        return None
    want = max(F_MIN, min(F_MAX, math.exp(-SLOPE * shrunk)))
    cur_f = current / base
    new_f = max(F_MIN, min(F_MAX, cur_f * max(STEP_DOWN, min(STEP_UP, want / cur_f))))
    new = int(float(f"{base * new_f:.2g}"))                  # round numbers, but never past the bounds
    new = max(ABS_FLOOR, min(int(base * F_MAX), max(int(base * F_MIN), new)))
    if abs(new - current) / current < 0.05:
        return None
    if new < current and backlog >= backlog_x * daily_cap:
        return None                                       # already more ready clips than will post
    return Change(new=new, wanted_factor=round(want, 2))
