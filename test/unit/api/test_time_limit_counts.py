"""A count's lifetime and its memory, with calls on a count serialized (design/22, after the
external review and its verification).

- A count ends at a ready answer about all its files only when no other call waits for it.
- Its intervals are exact and disjoint; joining two counts takes the union of their intervals,
  so time two counts ran at once is counted once (the verification's case of folded time,
  counted twice, gave a false "spent").
- Its list of intervals is bounded: beyond MAX_INTERVALS the two oldest become their hull, an
  over-count, the safe side.
- The global cap evicts idle counts only, oldest first; a count a call holds or waits for is
  never dropped or trimmed; with no room left a new count is not made, and the answer says that
  the call's time is not counted.
- A cancelled call releases its count's lock and records its interval.
"""

from __future__ import annotations

import asyncio

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import Clock, Fed, extent

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed


async def _take(clock: Clock, ids: set[str], at: float) -> readiness._Clock:
    """Take the count of a call that begins at `at`, on the fake clock."""
    clock.now = at
    taken = await readiness._take_counts(ids, at, at + 1)
    assert taken.clock is not None
    return taken.clock


@pytest.mark.asyncio
async def test_a_ready_answer_never_ends_a_count_another_call_waits_for(clock: Clock) -> None:
    one = await _take(clock, {"a", "b"}, 0.0)
    one.waiting += 1  # another call waits for the lock
    readiness._clock_done(one, 0.0, 10.0, ready_ids={"a", "b"})
    assert one in readiness._clocks and readiness._clock_of["a"] is one
    one.waiting -= 1
    again = await _take(clock, {"a", "b"}, 12.0)
    assert again is one and one.calls == 2
    readiness._clock_done(one, 12.0, 13.0, ready_ids={"a", "b"})  # no one waits: it ends
    assert readiness._clocks == [] and readiness._clock_of == {}


@pytest.mark.asyncio
async def test_a_ready_answer_about_some_files_never_ends_the_count(clock: Clock) -> None:
    one = await _take(clock, {"a", "b"}, 0.0)
    readiness._clock_done(one, 0.0, 10.0)
    two = await _take(clock, {"a"}, 11.0)
    readiness._clock_done(two, 11.0, 12.0, ready_ids={"a"})
    assert one in readiness._clocks and one.total() == 11.0


@pytest.mark.asyncio
async def test_a_join_counts_time_two_counts_ran_at_once_once(clock: Clock) -> None:
    """The verification's case: calls on a.nc and b.nc ran at once over [0, 160]; a 1 s call on
    a.nc at 335; then a call on both at 340 joins the counts: 161 s, not 321 (no false spent)."""
    a = await _take(clock, {"a"}, 0.0)
    b = await _take(clock, {"b"}, 0.0)
    readiness._clock_done(a, 0.0, 160.0)
    readiness._clock_done(b, 0.0, 160.0)
    a2 = await _take(clock, {"a"}, 335.0)
    readiness._clock_done(a2, 335.0, 336.0)
    joined = await _take(clock, {"a", "b"}, 340.0)
    assert joined.total() == 161.0 and joined.calls == 4
    assert readiness._limit_of(joined, 300, 340.0, 340.0).spent is False


def test_a_counts_intervals_are_bounded_by_their_hull(monkeypatch: pytest.MonkeyPatch) -> None:
    """Beyond MAX_INTERVALS the two oldest intervals become their hull: the gap between them is
    counted too, an over-count, the safe side (the limit is reached sooner)."""
    monkeypatch.setattr(readiness, "MAX_INTERVALS", 3)
    count = readiness._Clock(started=0.0)
    for k in range(5):
        count.add(k * 100.0, k * 100.0 + 1)
    assert len(count.done) == 3
    assert count.done[0] == (0.0, 201.0)  # three intervals of 1 s, and the two gaps
    assert count.total() == 203.0 >= 5.0


@pytest.mark.asyncio
async def test_the_global_cap_evicts_only_idle_counts(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 4)
    for n in range(2):
        c = await _take(clock, {f"x{n}", f"y{n}"}, float(n))
        readiness._clock_done(c, float(n), float(n) + 0.5)
    # within 15 minutes of their calls neither count is idle: there is no room, and none is
    # dropped to make it
    clock.now = 600.0
    assert (await readiness._take_counts({"x2", "y2"}, 600.0, 601.0)).full is True
    assert set(readiness._clock_of) == {"x0", "y0", "x1", "y1"}
    # once idle (15 minutes with no call), they are forgotten, and the new count fits
    await _take(clock, {"x2", "y2"}, 1000.6)
    assert set(readiness._clock_of) == {"x2", "y2"}


@pytest.mark.asyncio
async def test_a_count_a_call_holds_is_never_dropped_and_with_no_room_none_is_made(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 4)
    held = await _take(clock, {"a", "b", "c", "d"}, 0.0)  # running: never dropped, never trimmed
    clock.now = 1.0
    taken = await readiness._take_counts({"x"}, 1.0, 2.0)
    assert taken.full is True and taken.clock is None
    assert held in readiness._clocks and held.files == {"a", "b", "c", "d"}
    # a call on the held count's files and a new one, once the count is free: counted on the
    # count, the new file not added (no room, and the count is never trimmed to make it)
    readiness._clock_done(held, 0.0, 1.0)
    same = await _take(clock, {"a", "z"}, 2.0)
    assert same is held and held.files == {"a", "b", "c", "d"} and "z" not in readiness._clock_of


@pytest.mark.asyncio
async def test_with_no_room_the_answer_says_the_call_is_not_counted(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 2)
    await _take(clock, {"p", "q"}, clock.now)  # a running call fills the counts
    fed.add("a.nc", 100, owner="half")

    result = await readiness.ensure_readiness(extent(), 10, 300)

    assert "time_limit" not in result
    assert result["advice"].endswith(
        "This call's time is not counted toward your time_limit_s: the server already counts "
        "the time of as many files as it keeps."
    )


@pytest.mark.asyncio
async def test_a_cancelled_call_releases_its_count_and_records_its_time(
    fed: Fed, clock: Clock
) -> None:
    fed.add("a.nc", 100, owner="half")

    def cancel(n: int) -> None:
        if n == 2:
            raise asyncio.CancelledError

    clock.after_sleep = cancel
    with pytest.raises(asyncio.CancelledError):
        await readiness.ensure_readiness(extent(), 150, 300)

    (count,) = readiness._clocks
    assert not count.busy() and count.total() == 10.0


@pytest.mark.asyncio
async def test_a_call_cancelled_while_it_waits_for_the_lock_leaves_no_waiter(
    fed: Fed, clock: Clock
) -> None:
    a = fed.add("a.nc", 100, owner="half")
    running = await _take(clock, {a.fid}, clock.now)

    def cancel(n: int) -> None:
        if n == 3:
            raise asyncio.CancelledError

    clock.after_sleep = cancel
    with pytest.raises(asyncio.CancelledError):
        await readiness.ensure_readiness(extent(), 150, 300)

    assert running.waiting == 0 and running.lock.locked()  # still the running call's
