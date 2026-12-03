"""When the AI plan runs out: one shared flag, automatic failover, and a policy per task.

A subscription-based AI plan has a 5-hour and a weekly limit. If every automated step discovers that on its own, each
one fails, waits or retries separately. Instead the first step to hit the limit records it (with the reset time);
until then every step skips the plan and goes straight to a free fallback model. A single probe after 90 minutes
notices an early reset or a plan upgrade.

The important part is the policy: a fallback is only used for tasks where it was *tested* to be good enough. In
practice a free model rated stories acceptably (slightly more leniently, so the bar is raised) but wrote long
structured scripts with a dozen validation errors - so scripts wait for the plan instead of publishing a bad one.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

PROBE_AFTER, MAX_WAIT, DEFAULT_WAIT = timedelta(minutes=90), timedelta(days=8), timedelta(hours=1)
_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
           "nov": 11, "dec": 12}
_DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_TIME = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\b", re.I)
_MONTH_DAY = re.compile(r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
                        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+(\d{1,2})\b", re.I)
_WEEKDAY = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues?|wed|thur?s?|fri|sat|sun)\b", re.I)


class OutOfUsage(RuntimeError):
    """The plan's usage limit was hit (message usually contains the reset time)."""


class Declined(RuntimeError):
    """A policy refusal - not an outage, so never failed over."""


def parse_reset(message: str, now: datetime) -> datetime | None:
    """'resets 6:20pm' / 'resets Sat 6:20 PM' / 'resets Dec 5, 6pm' -> naive local datetime (+2 min), else None.
    A weekly limit names a weekday or date: reading only the time would assume 'tomorrow' and retry days too early."""
    m = _TIME.search(message or "")
    if not m:
        return None
    hh, mm = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0), int(m.group(2) or 0)
    t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    md, wd = _MONTH_DAY.search(message), _WEEKDAY.search(message)
    if md:
        t = datetime(now.year, _MONTHS[md.group(1)[:3].lower()], int(md.group(2)), hh, mm)
        if t < now - timedelta(days=1):
            t = t.replace(year=now.year + 1)
    elif wd:
        t += timedelta(days=(_DAYS[wd.group(1)[:3].lower()] - now.weekday()) % 7)
        if t <= now:
            t += timedelta(days=7)
    elif t <= now:
        t += timedelta(days=1)
    return t + timedelta(minutes=2)


class Breaker:
    """The shared flag, kept in a small JSON file (no prompts, no secrets)."""

    def __init__(self, path: Path, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.path, self.clock = Path(path), clock

    def _read(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def limited(self) -> bool:
        s, now = self._read(), self.clock()
        try:
            until, at = datetime.fromisoformat(s["until"]), datetime.fromisoformat(s["at"])
        except (KeyError, ValueError):
            return False
        return now < until and until - now <= MAX_WAIT and now - at < PROBE_AFTER

    def mark_limited(self, message: str = "") -> datetime:
        now = self.clock()
        t = parse_reset(message, now.astimezone().replace(tzinfo=None))
        until = t.astimezone(timezone.utc) if t else now + DEFAULT_WAIT
        until = max(now + timedelta(minutes=5), min(until, now + MAX_WAIT))
        self.path.write_text(json.dumps({"until": until.isoformat(), "at": now.isoformat()}), encoding="utf-8")
        return until

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


def answer(task: str, primary: Callable[[], str], fallback: Callable[[], str], breaker: Breaker,
           fallback_tasks: tuple[str, ...] = ("gate", "moments")) -> tuple[str, str]:
    """(reply, 'primary'|'fallback'). Plan first; on a limit (or any failure except a policy decline) the fallback answers -
    but only for tasks it is trusted with; the rest raise OutOfUsage and wait for the plan."""
    if breaker.limited():
        reason = "plan out of usage"
    else:
        try:
            return primary(), "primary"
        except Declined:
            raise
        except OutOfUsage as ex:
            breaker.mark_limited(str(ex))
            reason = str(ex)
        except Exception as ex:                                   # an outage of another kind: don't stall either
            reason = str(ex)
    if task not in fallback_tasks:
        raise OutOfUsage(f"{reason}; '{task}' waits for the plan (the fallback is not trusted with it)")
    return fallback(), "fallback"
