from datetime import datetime, timedelta, timezone

from publishing.daily_quota import DailyQuota, Post

Q = DailyQuota()
NOW = datetime(2026, 1, 10, 2, 0, tzinfo=timezone.utc)


def ago(minutes, ok=True):
    return Post(NOW - timedelta(minutes=minutes), ok)


def test_block_starts_the_previous_afternoon_before_the_start_time():
    assert Q.block_start(NOW) == datetime(2026, 1, 9, 15, 0, tzinfo=timezone.utc)
    assert Q.block_start(NOW.replace(hour=16)) == datetime(2026, 1, 10, 15, 0, tzinfo=timezone.utc)


def test_only_successful_posts_inside_the_block_count():
    posts = [ago(30), ago(40, ok=False), ago(60 * 12)]          # the last one is from the previous block
    assert Q.done(posts, NOW) == 1


def test_catch_up_run_uses_the_short_gap():
    posts = [ago(5)]
    assert Q.hold_reason(posts, NOW) == "waiting out the gap"
    assert Q.hold_reason(posts, NOW, catchup=True) is None


def test_behind_schedule_shrinks_the_gap():
    assert Q.hold_reason([ago(10)], NOW) is None                # 48 missing: the 9 minute gap applies
    nearly_done = [ago(10 * i) for i in range(1, 41)]           # 40 done, 9 missing: the normal gap applies
    assert Q.hold_reason(nearly_done, NOW) == "waiting out the gap"


def test_target_and_platform_cap_stop_posting():
    assert Q.hold_reason([ago(10 + i * 13) for i in range(49)], NOW, catchup=True) == "target met for this block"
    previous_block = [ago(12 * 60 + i) for i in range(50)]      # outside this block, inside 24 h
    assert Q.hold_reason(previous_block, NOW) == "platform rolling cap"


def test_repeated_failures_pause_instead_of_draining_the_queue():
    failed = [ago(30, False), ago(20, False), ago(10, False)]
    assert Q.hold_reason(failed, NOW) == "repeated failures"
    assert Q.hold_reason(failed, NOW + timedelta(hours=3)) is None
