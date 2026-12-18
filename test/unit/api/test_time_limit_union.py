"""The counts after the external review of batches 2 and 3 (design/22): exact unions, a lock wait
bounded by the limit's time left, resolving capped by it on a repeat call, and true answers.

1. A count's time is the union of its calls' intervals, each from when its call began. The first
   design clipped a call's start to the end of the count's last interval, so a call that began
   before a shorter one ran and ended lost the time before that one (the review: a call resolving
   for 95 s beside a 2 s call was counted 10 s of 100).
2. A call waiting for a count's lock with `time_limit_s` stops waiting when the count's time,
   the running call's time so far and its own reach the limit, and says the limit is spent; it
   no longer waits out its whole budget past the limit.
3. (A hint that capped a repeat call's resolving was dropped after the second verification:
   a call's resolving may take up to min(deadline_s, cap, time_limit_s), a stated limit.)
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
async def test_an_idle_count_is_forgotten_and_a_new_count_has_the_whole_limit(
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


# --- after the second verification (the contract's numbers in design/22) ------------------------


@pytest.mark.asyncio
async def test_a_spent_repeat_call_resolves_within_its_budget_and_looks_within_one_grace(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stated limit that replaced the hint: a call's resolving may take up to
    min(deadline_s, cap, time_limit_s); once the limit is spent, its look takes at most one
    grace."""
    for d in (1, 2):
        fed.add(f"log_2020010{d}.dat", 100, owner="half")
    await call(clock, deadline_s=150, time_limit_s=300)
    await call(clock, deadline_s=150, time_limit_s=300)
    given: list[float] = []
    graces: list[float] = []
    resolve = readiness._resolve
    spent_pass = readiness._spent_pass

    async def recorded_resolve(run, items):
        given.append(run.deadline - clock.now)
        return await resolve(run, items)

    async def recorded_pass(run, files, grace):
        graces.append(grace)
        return await spent_pass(run, files, grace)

    monkeypatch.setattr(readiness, "_resolve", recorded_resolve)
    monkeypatch.setattr(readiness, "_spent_pass", recorded_pass)

    third, _ = await call(clock, deadline_s=150, time_limit_s=300)

    assert given == [150.0] and graces == [readiness.ENSURE_GRACE_S]
    assert third["time_limit"]["spent"] is True


@pytest.mark.asyncio
async def test_a_join_hands_the_waiters_on_so_a_ready_answer_keeps_the_count(
    clock: Clock,
) -> None:
    """Counts item 4: a call waiting for count b when b is joined into a is a waiter of a, so a
    ready answer about a's files does not drop it (the second verification: it did, and the
    waiter then started a new count at zero)."""
    a = await _take(clock, {"a"}, 0.0)
    readiness._clock_done(a, 0.0, 1.0)
    b = await _take(clock, {"b"}, 1.0)
    b.waiting += 1  # a call waiting for b
    readiness._clock_done(b, 1.0, 91.0)
    joined = await _take(clock, {"a", "b"}, 91.1)
    readiness._clock_done(joined, 91.1, 91.2, ready_ids={"a", "b"})

    assert joined in readiness._clocks and joined.waiting == 1
    assert readiness._root(b) is joined


@pytest.mark.asyncio
async def test_a_call_that_stops_waiting_is_recorded_on_every_count_it_touched(
    clock: Clock,
) -> None:
    """The second verification, gap (b)(1): b has 150 s; a call holds a; a call on a and b
    waits until the limit of 300 s is spent and gives up. Its time is recorded on b too, so a
    later call on b alone sees the limit spent."""
    b = await _take(clock, {"b"}, 0.0)
    readiness._clock_done(b, 0.0, 150.0)
    await _take(clock, {"a"}, 150.0)  # held by a running call (no limit)

    taken = await readiness._take_counts({"a", "b"}, 150.0, 450.0, limit_s=300)

    assert taken.spent is not None and taken.lock_waited
    assert b.total() >= 299.0


@pytest.mark.asyncio
async def test_calls_that_stop_waiting_keep_a_count_within_its_interval_bound(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Counts item 13: the intervals of calls that gave up waiting are bounded like any other
    (the second verification: a separate list of them was not)."""
    monkeypatch.setattr(readiness, "MAX_INTERVALS", 8)
    held = await _take(clock, {"a"}, 0.0)
    for i in range(20):
        clock.now = 11.0 + i
        taken = await readiness._take_counts({"a"}, clock.now - 0.5, clock.now + 1, limit_s=10)
        assert taken.spent is not None

    assert len(held.done) + len(getattr(held, "pending", [])) <= 8


@pytest.mark.asyncio
async def test_a_short_lock_wait_is_a_lock_wait(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Counts items 15 and 16, the second verification's case: another call holds the count
    from the start; this call begins 98.4 s in, resolves for 0.6 s, waits 0.4 s for the lock,
    and its limit of 100 s is spent while it waits: it says so, not that its own resolving
    spent it."""
    a = fed.add("a.nc", 100, owner="half")
    t0 = clock.now
    await _take(clock, {a.fid}, t0)  # held from t0, no limit
    clock.now = t0 + 98.4
    resolve = readiness._resolve

    async def resolve_in_0_6_s(run, items):
        result = await resolve(run, items)
        clock.now = t0 + 99.0
        return result

    monkeypatch.setattr(readiness, "_resolve", resolve_in_0_6_s)

    result, _ = await call(clock, deadline_s=1, time_limit_s=100, files=[a.rel])

    assert SPENT_WHILE_WAITING in result["advice"]
    assert "by the time this call had found its files" not in result["advice"]


@pytest.mark.asyncio
async def test_files_left_out_of_a_full_count_are_said_to_be_uncounted(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second verification, gap (b)(2): with no room left, a file new to an existing count
    is not added to it; the answer now says that some files are not counted."""
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 2)
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    await call(clock, deadline_s=5, time_limit_s=None, files=[a.rel])
    other = await _take(clock, {"x"}, clock.now)  # another task's count, in use: no room

    result, _ = await call(clock, deadline_s=5, time_limit_s=300, files=[a.rel, b.rel])

    assert "Some of these files are not counted toward your time_limit_s" in result["advice"]
    assert other.lock.locked()


@pytest.mark.asyncio
async def test_a_waiter_whose_count_is_joined_and_answered_ready_takes_the_survivor(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second verification's case end to end, through the real wait loop: a call waits for
    count b; while it sleeps, b's call ends, a call on a and b joins b into a and answers ready.
    The waiter, handed on to a, keeps a from being dropped, wakes, takes a with its time, and
    leaves no waiter behind."""
    a = await _take(clock, {"a"}, 0.0)
    readiness._clock_done(a, 0.0, 1.0)
    b = await _take(clock, {"b"}, 1.0)  # held by a running call
    clock.now = 90.9
    real_sleep = readiness._sleep
    joined: list = []

    async def sleep_while_others_run(seconds: float) -> None:
        await real_sleep(seconds)
        if not joined:
            readiness._clock_done(b, 1.0, clock.now)  # b's call ends, not ready
            joiner = await readiness._take_counts({"a", "b"}, clock.now, clock.now + 1)
            joined.append(joiner.clock)
            readiness._clock_done(joiner.clock, clock.now, clock.now + 0.1, ready_ids={"a", "b"})

    monkeypatch.setattr(readiness, "_sleep", sleep_while_others_run)

    taken = await readiness._take_counts({"b"}, 90.9, 300.0)

    assert taken.clock is joined[0] is a
    assert taken.clock.total() >= 90.0  # b's call's time, not a count started at zero
    readiness._clock_done(taken.clock, 90.9, clock.now)
    assert readiness._root(b).waiting == 0 and a.waiting == 0


@pytest.mark.asyncio
async def test_a_count_a_call_gave_up_on_is_not_idle_at_once(clock: Clock) -> None:
    """A call that gives up at its limit records its interval on a free count it touched; that
    count's last activity is then now, so it is not forgotten as idle by the next call."""
    b = await _take(clock, {"b"}, 0.0)
    readiness._clock_done(b, 0.0, 10.0)  # last at 10
    await _take(clock, {"a"}, 905.0)  # held by a running call

    gave_up = await readiness._take_counts({"a", "b"}, 905.0, 1200.0, limit_s=20)
    assert gave_up.spent is not None
    clock.now += 1.0

    taken = await readiness._take_counts({"b"}, clock.now, clock.now + 1)

    assert taken.clock is b and b.total() >= 19.0


@pytest.mark.asyncio
async def test_a_spent_call_also_says_when_files_were_left_uncounted(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 2)
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    await call(clock, deadline_s=5, time_limit_s=5, files=[a.rel])  # spent
    await _take(clock, {"x"}, clock.now)  # another task's count, in use: no room

    result, _ = await call(clock, deadline_s=5, time_limit_s=5, files=[a.rel, b.rel])

    assert result["time_limit"]["spent"] is True
    assert "Some of these files are not counted toward your time_limit_s" in result["advice"]
