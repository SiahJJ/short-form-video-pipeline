from analytics.steering import (ABS_FLOOR, F_MAX, F_MIN, GROUP_CAPS, groups_of, next_threshold, shrunk_lift, tier)


def test_shrinkage_stops_one_viral_post_looking_like_a_star():
    assert shrunk_lift([4.5]) < 0.6                              # n=1: shrunk by 1/9
    assert shrunk_lift([4.5] * 60) > 3.9                         # consistently great, well sampled
    assert shrunk_lift([]) == 0.0


def test_tiers():
    assert tier(3, 4.0) == "explore"                              # too few posts, however good
    assert tier(40, 2.0) == "strong"
    assert tier(40, 0.8) == "winner"
    assert tier(40, 0.3) == "established"
    assert tier(40, -0.3) == "laggard"
    assert groups_of("explore") == []                             # explorers are never group-capped
    assert "winners" in groups_of("strong") and "winners" not in groups_of("established")


def test_exploration_share_is_guaranteed():
    assert GROUP_CAPS["proven"] <= 35                             # >= 15 of 50 posts go to creators still being learned


def test_winner_threshold_drops_slowly_and_stays_bounded():
    t = 1_500_000
    for _ in range(20):                                           # many weeks of the same strong signal
        c = next_threshold(t, 1_500_000, n=50, shrunk=2.0)
        if c is None:
            break
        assert c.new >= t * 0.79                                  # never more than ~20% in one step
        t = c.new
    assert t >= 1_500_000 * F_MIN * 0.99                          # bounded relative to the original


def test_laggard_threshold_rises_but_is_capped():
    t = 1_000_000
    for _ in range(20):
        c = next_threshold(t, 1_000_000, n=50, shrunk=-1.0)
        if c is None:
            break
        assert c.new <= t * 1.30                                  # 25% step + rounding to 2 significant digits
        t = c.new
    assert t <= 1_000_000 * F_MAX                                 # hard bound, rounding included


def test_no_change_without_signal_or_samples():
    assert next_threshold(1_000_000, 1_000_000, n=5, shrunk=2.0) is None     # too few posts
    assert next_threshold(1_000_000, 1_000_000, n=50, shrunk=0.05) is None   # inside the dead zone


def test_backlog_blocks_lowering_but_not_raising():
    assert next_threshold(1_000_000, 1_000_000, n=50, shrunk=1.5, backlog=30, daily_cap=6) is None
    assert next_threshold(1_000_000, 1_000_000, n=50, shrunk=1.5, backlog=3, daily_cap=6) is not None
    assert next_threshold(1_000_000, 1_000_000, n=50, shrunk=-1.0, backlog=30, daily_cap=2) is not None


def test_absolute_floor():
    c = next_threshold(25_000, 25_000, n=50, shrunk=3.0)
    assert c is None or c.new >= ABS_FLOOR
