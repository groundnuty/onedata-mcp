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


# --- after the verification of the review -------------------------------------------------------


@pytest.mark.asyncio
async def test_calls_without_a_limit_give_their_extent_a_hint_too(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two calls with no limit took 300 s; a call with time_limit_s 300 for the same extent
    resolves within the grace, as after limited calls."""
    for d in (1, 2):
        fed.add(f"log_2020010{d}.dat", 100, owner="half")
    await call(clock, deadline_s=150, time_limit_s=None)
    await call(clock, deadline_s=150, time_limit_s=None)
    given: list[float] = []
    resolve = readiness._resolve

    async def recorded(run, items):
        given.append(run.deadline - clock.now)
        return await resolve(run, items)

    monkeypatch.setattr(readiness, "_resolve", recorded)

    third, _ = await call(clock, deadline_s=150, time_limit_s=300)

    assert given and given[0] <= readiness.ENSURE_GRACE_S
    assert third["time_limit"]["spent"] is True


@pytest.mark.asyncio
async def test_a_hint_follows_its_count_into_a_join(fed: Fed, clock: Clock) -> None:
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    await call(clock, deadline_s=5, time_limit_s=None, files=[a.rel])
    await call(clock, deadline_s=5, time_limit_s=None, files=[b.rel])
    await call(clock, deadline_s=5, time_limit_s=None, files=[a.rel, b.rel])  # joins the two

    (joined,) = readiness._clocks
    assert readiness._hinted_clock(readiness._extent_key(extent(files=[a.rel])), 0.0) is joined
    assert readiness._hinted_clock(readiness._extent_key(extent(files=[b.rel])), 0.0) is joined


@pytest.mark.asyncio
async def test_an_idle_count_hints_nothing_and_a_new_count_has_the_whole_limit(
    fed: Fed, clock: Clock
) -> None:
    """The verification: a task spent its limit; more than 15 minutes later another task, same
    extent, found the idle count through the hint, got no time, and placed no hold. An idle
    count hints nothing, and the time a call has comes from the count it takes."""
    for d in (1, 2):
        fed.add(f"log_2020010{d}.dat", 100, owner="half")
    await call(clock, deadline_s=150, time_limit_s=150)  # spent
    clock.now += readiness.CLOCK_IDLE_S + 10

    later, took = await call(clock, deadline_s=150, time_limit_s=150)

    assert took == 150  # the whole limit, on a new count: not 0 s from the idle one's hint
    assert later["time_limit"]["calls"] == 1


@pytest.mark.asyncio
async def test_a_limit_spent_by_another_call_while_this_one_resolved_is_not_spent_before_it(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another call ran 0.5 to 100 s while this one (begun at 0) resolved; the limit of 100 s
    was spent while this call ran, not before it began: it is not told it did not wait."""
    a = fed.add("a.nc", 100, owner="half")
    resolve = readiness._resolve
    t0 = clock.now  # this call begins here

    async def another_call_meanwhile(run, items):
        result = await resolve(run, items)
        clock.now = t0 + 100.0
        other = await readiness._take_counts({a.fid}, t0 + 0.5, t0 + 200.0)
        readiness._clock_done(other.clock, t0 + 0.5, t0 + 100.0)
        return result

    monkeypatch.setattr(readiness, "_resolve", another_call_meanwhile)

    result, _ = await call(clock, deadline_s=150, time_limit_s=100, files=[a.rel])

    assert DID_NOT_WAIT not in result["advice"]
    assert result["time_limit"]["spent"] is True


@pytest.mark.asyncio
async def test_a_limit_spent_before_a_lock_wait_began_is_said_so(fed: Fed, clock: Clock) -> None:
    """300 s of 300 counted; another call (no limit) holds the count; a call with the limit
    begins: it did not wait, the limit having been spent before it began, not while it waited."""
    a = fed.add("a.nc", 100, owner="half")
    counted = await _take(clock, {a.fid}, 0.0)
    readiness._clock_done(counted, 0.0, 300.0)
    await _take(clock, {a.fid}, 310.0)
    clock.now = 320.0

    result, took = await call(clock, deadline_s=150, time_limit_s=300, files=[a.rel])

    assert took == 0
    assert DID_NOT_WAIT in result["advice"] and SPENT_WHILE_WAITING not in result["advice"]


@pytest.mark.asyncio
async def test_a_call_that_stops_waiting_at_the_limit_is_counted(clock: Clock) -> None:
    """The verification's case: call 2 began at 0 and resolved until 12; call 1 holds the count
    from 10 to 13; call 2, limit 10, stops waiting at 12. Its time is counted (from 0) when the
    count is next recorded, and its call too: a third call sees the limit spent."""
    one = await _take(clock, {"a"}, 10.0)
    clock.now = 12.0
    taken = await readiness._take_counts({"a"}, 0.0, 200.0, limit_s=10)
    assert taken.spent is not None
    readiness._clock_done(one, 10.0, 13.0)

    assert one.done == [(0.0, 13.0)] and one.calls == 2


# --- after the advisor's reading of the verification's fixes -------------------------------------


@pytest.mark.asyncio
async def test_a_spent_repeat_call_resolves_and_reads_within_one_grace(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolving and the one look of a spent repeat call share one grace: a listing that took
    15 s leaves the look at most 5 s, never a second grace."""
    for d in (1, 2):
        fed.add(f"log_2020010{d}.dat", 100, owner="half")
    await call(clock, deadline_s=150, time_limit_s=300)
    await call(clock, deadline_s=150, time_limit_s=300)
    fed.route_latency["listing"] = 15.0
    given: list[float] = []
    spent_pass = readiness._spent_pass

    async def recorded(run, files, grace):
        given.append(grace)
        return await spent_pass(run, files, grace)

    monkeypatch.setattr(readiness, "_spent_pass", recorded)

    _, took = await call(clock, deadline_s=150, time_limit_s=300)

    assert given and given[0] <= readiness.ENSURE_GRACE_S - 15 + 1
    assert took <= readiness.ENSURE_GRACE_S + 1


@pytest.mark.asyncio
async def test_a_limit_spent_by_the_calls_own_resolving_while_another_runs_is_said_so(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The verification's own case, through the tool: the call resolves for 12 s against a
    limit of 10 while another call takes the count at 10. It never waited for that call: it
    says how long it took, not that it waited, nor that the limit was spent when it began."""
    a = fed.add("a.nc", 100, owner="half")
    resolve = readiness._resolve
    t0 = clock.now

    async def slow_resolve_beside_another(run, items):
        result = await resolve(run, items)
        clock.now = t0 + 10.0
        await readiness._take_counts({a.fid}, t0 + 10.0, t0 + 11.0)  # the other call, running
        clock.now = t0 + 12.0
        return result

    monkeypatch.setattr(readiness, "_resolve", slow_resolve_beside_another)

    result, took = await call(clock, deadline_s=150, time_limit_s=10, files=[a.rel])

    assert took == 12
    assert SPENT_WHILE_WAITING not in result["advice"]
    assert DID_NOT_WAIT not in result["advice"]
    assert "This call took 12 s." in result["advice"]
    assert result["time_limit"]["spent"] is True


@pytest.mark.asyncio
async def test_hints_are_bounded_and_go_with_their_count(fed: Fed, clock: Clock) -> None:
    """A hint's key is a digest of the extent, not the extent itself (up to 20 items of 20,000
    names), and a count that is dropped takes its hints with it."""
    a = fed.add("a.nc", 100, owner="half")
    await call(clock, deadline_s=5, time_limit_s=None, files=[a.rel])

    (key,) = readiness._extent_hint
    assert len(key) == 64
    (count,) = readiness._clocks
    readiness._drop_clock(count)
    assert readiness._extent_hint == {}
