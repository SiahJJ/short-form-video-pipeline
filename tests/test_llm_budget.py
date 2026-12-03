from datetime import datetime, timedelta, timezone

import pytest

from llm.budget import Breaker, Declined, OutOfUsage, answer, parse_reset

NOW = datetime(2026, 12, 2, 12, 0)          # a Wednesday, noon


def test_reset_time_understands_weekly_and_dated_limits():
    f = lambda m: parse_reset(m, NOW)
    assert f("5-hour limit reached - resets 6:20pm") == datetime(2026, 12, 2, 18, 22)
    assert f("resets 9am") == datetime(2026, 12, 3, 9, 2)                       # already past today -> tomorrow
    assert f("Weekly limit reached - resets Sat 6:20 PM") == datetime(2026, 12, 5, 18, 22)   # NOT tomorrow
    assert f("limit will reset Dec 5, 6pm") == datetime(2026, 12, 5, 18, 2)
    assert f("limit reached") is None
    assert f("next month 5 pm") == datetime(2026, 12, 2, 17, 2)                 # 'month' is not 'Mon'


def make(tmp_path, start):
    clock = {"now": start}
    return Breaker(tmp_path / "limit.json", clock=lambda: clock["now"]), clock


def test_flag_blocks_until_reset_then_probes_after_90_minutes(tmp_path):
    t0 = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
    b, clock = make(tmp_path, t0)
    assert not b.limited()
    b.mark_limited("resets Sat 6:20 PM")
    assert b.limited()
    clock["now"] = t0 + timedelta(minutes=89)
    assert b.limited()                                   # still skipping the plan
    clock["now"] = t0 + timedelta(minutes=91)
    assert not b.limited()                               # one probe is allowed (early reset or an upgrade)
    b.mark_limited("resets Sat 6:20 PM")                 # the probe failed -> the clock restarts
    assert b.limited()
    b.clear()
    assert not b.limited()


def test_unparseable_limit_defaults_to_an_hour(tmp_path):
    t0 = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
    b, _ = make(tmp_path, t0)
    assert b.mark_limited("limit reached") == t0 + timedelta(hours=1)


def boom_limit():
    raise OutOfUsage("limit reached - resets 6pm")


def test_light_tasks_fail_over_but_scripts_wait(tmp_path):
    b, _ = make(tmp_path, datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc))
    assert answer("gate", boom_limit, lambda: "free", b) == ("free", "fallback")
    assert b.limited()                                    # the first limit hit told everyone
    calls = []
    assert answer("moments", lambda: calls.append(1) or "plan", lambda: "free", b) == ("free", "fallback")
    assert calls == []                                    # the plan was not even tried while flagged
    with pytest.raises(OutOfUsage, match="waits for the plan"):
        answer("script", lambda: "plan", lambda: "free", b)


def test_policy_declines_and_other_errors(tmp_path):
    b, _ = make(tmp_path, datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc))

    def declined():
        raise Declined("policy")
    with pytest.raises(Declined):
        answer("gate", declined, lambda: "free", b)       # a refusal is not an outage
    assert not b.limited()

    def broken():
        raise RuntimeError("no JSON")
    assert answer("gate", broken, lambda: "free", b) == ("free", "fallback")
    assert not b.limited()                                # a generic failure does not flag the plan as out of usage
    assert answer("gate", lambda: "plan", lambda: "free", b) == ("plan", "primary")
