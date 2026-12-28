"""The shared daily and concurrency caps (SPEC section 7, cost protection)."""
import threading
from datetime import date, timedelta

from tribunal.ui.limits import TrialLimits


def test_the_daily_cap_blocks_the_next_trial_with_a_clear_reason():
    lim = TrialLimits(daily_cap=2, max_concurrent=5)
    for _ in range(2):
        assert lim.try_start().ok
        lim.finish()
    blocked = lim.try_start()
    assert not blocked.ok and "daily limit of 2" in blocked.reason and "midnight UTC" in blocked.reason
    assert lim.started_today() == 2 and lim.running() == 0


def test_the_concurrency_cap_blocks_until_a_trial_finishes():
    lim = TrialLimits(daily_cap=10, max_concurrent=1)
    assert lim.try_start().ok
    blocked = lim.try_start()
    assert not blocked.ok and "running right now" in blocked.reason
    assert lim.started_today() == 1  # a refused start is not counted
    lim.finish()
    assert lim.try_start().ok and lim.started_today() == 2


def test_the_count_resets_at_midnight_utc():
    day = {"d": date(2026, 12, 23)}
    lim = TrialLimits(1, 1, today=lambda: day["d"])
    assert lim.try_start().ok
    lim.finish()
    assert not lim.try_start().ok
    day["d"] += timedelta(days=1)
    assert lim.started_today() == 0 and lim.try_start().ok


def test_finish_never_goes_below_zero():
    lim = TrialLimits(5, 2)
    lim.finish()
    lim.finish()
    assert lim.running() == 0 and lim.try_start().ok and lim.try_start().ok and not lim.try_start().ok


def test_many_visitors_at_once_cannot_get_past_the_cap():
    lim = TrialLimits(daily_cap=10, max_concurrent=100)
    results, barrier = [], threading.Barrier(50)

    def visitor():
        barrier.wait()
        results.append(lim.try_start().ok)

    threads = [threading.Thread(target=visitor) for _ in range(50)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(results) == 10 and lim.started_today() == 10


def test_each_version_has_its_own_daily_cap_and_they_share_the_concurrency_cap():
    lim = TrialLimits({"v1": 2, "v2": 1}, max_concurrent=2)
    assert lim.try_start("v2").ok
    lim.finish("v2")
    blocked = lim.try_start("v2")
    assert not blocked.ok and "daily limit of 1 new v2 trials" in blocked.reason
    assert lim.try_start("v1").ok and lim.try_start("v1").ok
    assert (lim.started_today("v1"), lim.started_today("v2"), lim.running("v1"), lim.running("v2")) == (2, 1, 2, 0)
    both = TrialLimits({"v1": 9, "v2": 9}, max_concurrent=2)
    assert both.try_start("v1").ok and both.try_start("v2").ok
    assert "running right now" in both.try_start("v1").reason and "running right now" in both.try_start("v2").reason
