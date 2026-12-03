"""Meeting a daily posting target on a PC that sleeps.

A rolling 24-hour cap answers "may I post now?". It does not answer "will N posts have gone out today?" once the
machine is only awake part of the day. This module adds that:

* The day is a block with a fixed start (for example 15:00 to 15:00), so "how many are still missing?" is well defined.
* While behind, the gap shrinks to a catch-up gap; a scheduled catch-up run posts the rest in succession.
* The platform's own rolling cap still wins, failed posts do not count towards the target, and repeated failures stop
  the run instead of burning through the queue.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta


@dataclass(frozen=True)
class Post:
    at: datetime
    ok: bool = True


@dataclass(frozen=True)
class DailyQuota:
    target: int = 49                  # posts wanted in each block
    platform_cap_24h: int = 50        # the platform's rolling limit
    day_starts: time = time(15, 0)
    normal_gap_min: int = 28
    catchup_gap_min: int = 9
    succession_gap_min: int = 3       # during a scheduled catch-up run
    behind_by: int = 10               # "behind" = more than this many still missing
    max_failures: int = 3
    failure_pause: timedelta = timedelta(hours=2)

    def block_start(self, now: datetime) -> datetime:
        start = datetime.combine(now.date(), self.day_starts, tzinfo=now.tzinfo)
        return start if start <= now else start - timedelta(days=1)

    def done(self, posts: list[Post], now: datetime) -> int:
        return sum(p.ok and p.at >= self.block_start(now) for p in posts)

    def hold_reason(self, posts: list[Post], now: datetime, catchup: bool = False) -> str | None:
        """Why nothing should be posted right now, or None to post."""
        ordered = sorted(posts, key=lambda p: p.at)
        good = [p.at for p in ordered if p.ok]
        done = self.done(ordered, now)
        if done >= self.target:
            return "target met for this block"
        if sum(t > now - timedelta(hours=24) for t in good) >= self.platform_cap_24h:
            return "platform rolling cap"
        recent = ordered[-self.max_failures:]
        if len(recent) == self.max_failures and not any(p.ok for p in recent) and recent[-1].at > now - self.failure_pause:
            return "repeated failures"
        gap = self.normal_gap_min
        if self.target - done > self.behind_by:
            gap = min(gap, self.catchup_gap_min)
        if catchup:
            gap = self.succession_gap_min
        if good and good[-1] > now - timedelta(minutes=gap):
            return "waiting out the gap"
        return None
