"""The counts after the external review of batches 2 and 3 (design/22): exact unions, a lock wait
bounded by the limit's time left, resolving capped by it on a repeat call, and true answers.

1. A count's time is the union of its calls' intervals, each from when its call began. The first
   design clipped a call's start to the end of the count's last interval, so a call that began
   before a shorter one ran and ended lost the time before that one (the review: a call resolving
   for 95 s beside a 2 s call was counted 10 s of 100).
2. A call waiting for a count's lock with `time_limit_s` stops waiting when the count's time,
   the running call's time so far and its own reach the limit, and says the limit is spent; it
   no longer waits out its whole budget past the limit.
3. A repeat call for the same extent finds its count before resolving (a hint), and caps its
   resolving by the time left, plus the confirmation's grace once it is spent.
4. "This call did not wait" is said only of a call that found the limit spent before it began,
   not of one that waited for another call; a call that waited for another until its per-call
   wait cap ran out says that cap, not deadline_s.
"""

from __future__ import annotations

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import Clock, Fed, extent

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed

DID_NOT_WAIT = "This call did not wait: your time limit was already spent when it began."
SPENT_WHILE_WAITING = (
    "your time limit was spent while this call waited for another call for these files to end"
)


async def call(clock: Clock, *, deadline_s: int, time_limit_s: int | None, **item) -> tuple:
    began = clock.now
    result = await readiness.ensure_readiness(extent(**item), deadline_s, time_limit_s)
    return result, clock.now - began


async def _take(clock: Clock, ids: set[str], at: float) -> readiness._Clock:
    clock.now = at
    taken = await readiness._take_counts(ids, at, at + 1)
    assert taken.clock is not None
    return taken.clock


@pytest.mark.asyncio
async def test_a_call_that_began_before_a_shorter_one_is_counted_from_its_start(
    clock: Clock,
) -> None:
    """The review's case: call 2 began at 0 and resolved until 95; call 1 ran 90 to 92 and
    ended; call 2 then took the count. Its time counts from 0: 95 s at 95, 100 s at its end."""
    one = await _take(clock, {"a"}, 90.0)
    readiness._clock_done(one, 90.0, 92.0)
    two = await _take(clock, {"a"}, 95.0)  # its call began at 0

    assert readiness._limit_of(two, 100, 0.0, 95.0).total_s == 95.0
    readiness._clock_done(two, 0.0, 100.0)
    assert two.total() == 100.0 and two.done == [(0.0, 100.0)]


@pytest.mark.asyncio
async def test_a_lock_wait_ends_when_the_limit_is_spent(fed: Fed, clock: Clock) -> None:
    """290 s of 300 counted; another call (no limit) holds the count from 300. A call with
    time_limit_s 300 stops waiting once 10 s more have passed, places nothing, and says that
    the limit was spent while it waited, not that its deadline_s ran out, nor to call again."""
    a = fed.add("a.nc", 100, owner="half")
    counted = await _take(clock, {a.fid}, 0.0)
    readiness._clock_done(counted, 0.0, 290.0)
    await _take(clock, {a.fid}, 300.0)  # the running call, holding the count

    result, took = await call(clock, deadline_s=150, time_limit_s=300, files=[a.rel])

    assert took <= 10 + readiness.LOCK_POLL_S
    assert SPENT_WHILE_WAITING in result["advice"]
    assert "Call again to keep waiting" not in result["advice"]
    assert "Stop and report" in result["advice"]
    assert result["time_limit"]["spent"] is True and not fed.rules


@pytest.mark.asyncio
async def test_a_repeat_call_caps_its_resolving_by_the_time_left(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two calls spent the 300 s; the third, for the same extent, knows its count before it
    resolves, so its resolving is given the confirmation's grace, not its deadline_s (a slow
    listing could otherwise take up to 150 s past the limit). The fake clock cannot cut a slow
    request, so the deadline the resolving is given is what is checked."""
    for d in (1, 2):
        fed.add(f"log_2020010{d}.dat", 100, owner="half")
    await call(clock, deadline_s=150, time_limit_s=300)
    second, _ = await call(clock, deadline_s=150, time_limit_s=300)
    assert second["time_limit"]["spent"] is True
    given: list[float] = []
    resolve = readiness._resolve

    async def recorded(run, items):
        given.append(run.deadline - clock.now)
        return await resolve(run, items)

    monkeypatch.setattr(readiness, "_resolve", recorded)

    third, took = await call(clock, deadline_s=150, time_limit_s=300)

    assert given and given[0] <= readiness.ENSURE_GRACE_S
    assert took <= readiness.ENSURE_GRACE_S
    assert third["time_limit"]["spent"] is True
    assert "Call again to keep waiting" not in third["advice"]
    # a first call for another extent knows no count: its resolving has its whole budget
    given.clear()
    await call(clock, deadline_s=150, time_limit_s=300, files=["log_20200101.dat"])
    assert given == [150.0]


@pytest.mark.asyncio
async def test_a_call_that_waited_for_another_is_not_told_it_did_not_wait(
    fed: Fed, clock: Clock
) -> None:
    """A call (no limit) holds the count from 0; a call with time_limit_s 100 begins at 10 and
    waits for it. When the running call ends at 100 the limit is spent: the answer says it was
    spent while this call waited, never that it was spent when this call began."""
    a = fed.add("a.nc", 100, owner="half")
    running = await _take(clock, {a.fid}, 0.0)
    first = clock.sleeps + 1

    def end_at_100(n: int) -> None:
        if clock.now >= 100.0 and running.lock.locked():
            readiness._clock_done(running, 0.0, clock.now)

    clock.after_sleep = end_at_100
    clock.now = 10.0
    assert first
    result, _ = await call(clock, deadline_s=150, time_limit_s=100, files=[a.rel])

    assert DID_NOT_WAIT not in result["advice"]
    assert SPENT_WHILE_WAITING in result["advice"]


@pytest.mark.asyncio
async def test_a_lock_wait_cut_by_the_wait_cap_says_the_cap(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The operator's cap (30 s) is below the call's deadline_s (150): a call that waits it out
    for another call says that its wait, at most about 30 s a call, ran out, not deadline_s."""
    monkeypatch.setenv(readiness.MAX_WAIT_ENV, "30")
    a = fed.add("a.nc", 100, owner="half")
    await _take(clock, {a.fid}, 0.0)

    result, took = await call(clock, deadline_s=150, time_limit_s=None, files=[a.rel])

    assert took == 30
    assert "deadline_s ran out" not in result["advice"]
    assert "this call's wait, at most about 30 s a call, ran out" in result["advice"]


@pytest.mark.asyncio
async def test_a_limit_below_deadline_s_ends_a_lock_wait_as_spent_not_busy(
    fed: Fed, clock: Clock
) -> None:
    """time_limit_s 10 with deadline_s 150, another call holding the count: the call stops at
    the limit, and says the limit was spent while it waited; it never blames deadline_s, nor
    advises calling again to wait."""
    a = fed.add("a.nc", 100, owner="half")
    await _take(clock, {a.fid}, 0.0)

    result, took = await call(clock, deadline_s=150, time_limit_s=10, files=[a.rel])

    assert took <= 10 + readiness.LOCK_POLL_S
    assert SPENT_WHILE_WAITING in result["advice"]
    assert "deadline_s ran out" not in result["advice"]
    assert "Call again to keep waiting" not in result["advice"]
