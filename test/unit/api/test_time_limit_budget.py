"""time_limit_s never lets a call wait past the task's limit (the external review of design/22,
BLOCKING 1 and 2).

1. The limit caps the call's budget before anything is resolved, and "already spent" is decided
   from the time counted before this call began: the time the call itself takes to resolve its
   extent is never read as the limit having been spent before it (with any request latency, a
   first call with `time_limit_s` 1 was told it "did not wait", and placed no hold).
2. The count's time left is read again before the holds are placed and on every poll, so a call
   whose count is joined to another, or beside which another call ran, stops at the limit.

The federation is test_readiness.py's fake, on its fake clock; `fed.latency` makes every request
take fake time.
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

DID_NOT_WAIT = "This call did not wait"


async def call(clock: Clock, *, deadline_s: int, time_limit_s: int | None, **item) -> tuple:
    began = clock.now
    result = await readiness.ensure_readiness(extent(**item), deadline_s, time_limit_s)
    return result, clock.now - began


def _being_written(fed: Fed, n: int = 2) -> list:
    return [fed.add(f"log_2020010{d}.dat", 100, owner="half") for d in range(1, n + 1)]


@pytest.mark.asyncio
async def test_a_first_call_with_a_one_second_limit_and_request_latency_waits_and_holds(
    fed: Fed, clock: Clock
) -> None:
    """BLOCKING 1.1: with 50 ms a request, resolving takes some of the one second; that is this
    call's own time, not a limit spent before it, so it places its holds and waits what is
    left, and says how long it took, never that it did not wait."""
    files = _being_written(fed)
    fed.latency = 0.05

    result, took = await call(clock, deadline_s=150, time_limit_s=1)

    assert DID_NOT_WAIT not in result["advice"]
    assert "This call took " in result["advice"] and result["time_limit"]["calls"] == 1
    assert fed.rules and {r["fileId"] for r in fed.rules.values()} <= {f.fid for f in files}
    assert "limit_spent" not in result.get("hold_failed", {}).get("causes", {})
    assert result["time_limit"]["spent"] is True
    assert took <= 1 + readiness.ENSURE_GRACE_S


@pytest.mark.asyncio
async def test_a_call_begun_with_about_one_second_left_is_not_told_it_did_not_wait(
    fed: Fed, clock: Clock
) -> None:
    """BLOCKING 1.1: 299 s counted, so the answer said 1 s is left; the next call, with request
    latency, has a fraction of it left once resolved. It was not spent when the call began, so
    the call waits what is left (none to speak of) and says how long it took."""
    _being_written(fed)
    await call(clock, deadline_s=150, time_limit_s=300)
    second, _ = await call(clock, deadline_s=149, time_limit_s=300)
    assert second["time_limit"]["left_s"] == 1 and second["time_limit"]["spent"] is False
    fed.latency = 0.1

    third, took = await call(clock, deadline_s=150, time_limit_s=300)

    assert DID_NOT_WAIT not in third["advice"]
    assert "This call took" in third["advice"] and third["time_limit"]["spent"] is True
    assert took <= 1 + readiness.ENSURE_GRACE_S


@pytest.mark.asyncio
async def test_did_not_wait_is_said_only_when_the_limit_was_spent_before_the_call(
    fed: Fed, clock: Clock
) -> None:
    _being_written(fed)
    await call(clock, deadline_s=150, time_limit_s=100)  # 100 s: spent
    fed.latency = 0.05

    late, _ = await call(clock, deadline_s=150, time_limit_s=100)

    assert DID_NOT_WAIT in late["advice"]


@pytest.mark.asyncio
async def test_the_limit_caps_the_budget_before_anything_is_resolved(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BLOCKING 1.2: the provider's id and the listing are read within the limit, not within
    deadline_s: a hanging /configuration is cut at 10 s, not 150 s."""
    _being_written(fed)
    seen: list[float] = []

    async def hanging(deadline: float) -> str:
        seen.append(deadline - clock.now)
        raise TimeoutError

    monkeypatch.setattr(readiness, "_local_id_within", hanging)

    result, _ = await call(clock, deadline_s=150, time_limit_s=10)

    assert seen == [10.0]
    assert "No file was resolved" in result["advice"]


@pytest.mark.asyncio
async def test_a_slow_resolve_past_the_limit_says_how_long_it_took_not_that_it_did_not_wait(
    fed: Fed, clock: Clock
) -> None:
    """BLOCKING 1.2, the branch the verification found untested: the listing's one page takes
    11 s (below deadline_s, so resolving succeeds) against a 10 s limit. The call is the first of
    its count, so the limit was not spent before it: it makes the no-wait pass, places nothing,
    and says how long it took, never that it did not wait."""
    _being_written(fed)
    fed.route_latency["listing"] = 11.0

    result, took = await call(clock, deadline_s=150, time_limit_s=10)

    assert result["resolved_files"] == 2  # resolving succeeded
    assert DID_NOT_WAIT not in result["advice"]
    assert "This call took 11 s." in result["advice"]
    assert result["time_limit"]["spent"] is True and result["time_limit"]["calls"] == 1
    assert not fed.rules  # nothing placed past the limit
    assert took <= 11 + readiness.ENSURE_GRACE_S


# --- the count is serialized: no call runs beside another on the same files -----------------------
#
# The verification of the review found a count joined while a call was placing or polling could
# still carry it past the limit, through a deadline read once. Calls on the same count are now
# serialized (`_take_counts`): a call waits, within its own budget, for any call holding a count
# its files touch, and the count cannot change while it is held, so its time is read once.


async def _hold(fed: Fed, clock: Clock, ids: set[str]):
    """A call running on these files' count (its lock held), for the tests to end at will."""
    taken = await readiness._take_counts(ids, clock.now, clock.now + 1)
    assert taken.clock is not None and taken.clock.lock.locked()
    return taken.clock


@pytest.mark.asyncio
async def test_overlapping_calls_are_serialized_and_the_total_stays_within_the_limit(
    fed: Fed, clock: Clock
) -> None:
    """A call on a.nc runs (100 s of it); a call on a.nc and b.nc (time_limit_s 120) waits for
    it, then has the 20 s left of the limit, read once: the total is the limit, the running
    call's time counted once, never past it and one confirmation."""
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    began = clock.now
    running = await _hold(fed, clock, {a.fid})
    first = clock.sleeps + 1

    def end_after_100_s(n: int) -> None:
        if n == first + 199:  # 200 polls of 0.5 s for the lock
            readiness._clock_done(running, began, clock.now)

    clock.after_sleep = end_after_100_s
    result, took = await call(clock, deadline_s=150, time_limit_s=120, files=[a.rel, b.rel])

    (count,) = readiness._clocks
    assert count.done == [(began, began + 120)]  # the union: the waiting call's time once
    assert count.total() == 120 <= 120 + readiness.ENSURE_GRACE_S
    assert result["time_limit"]["calls"] == 2 and result["time_limit"]["spent"] is True
    assert took == 120  # 100 s waiting for the lock, then the 20 s the limit left


@pytest.mark.asyncio
async def test_a_call_whose_deadline_passes_while_it_waits_for_the_lock_says_so(
    fed: Fed, clock: Clock
) -> None:
    """Another call holds the count for longer than this call's deadline_s: this one waits its
    own deadline_s out, checks and places nothing, says that another call for these files is
    running, and its time is counted toward nothing."""
    a = fed.add("a.nc", 100, owner="half")
    running = await _hold(fed, clock, {a.fid})
    total_before = running.total()

    result, took = await call(clock, deadline_s=5, time_limit_s=300, files=[a.rel])

    assert took == 5 and result["ready"] is False and "time_limit" not in result
    assert result["advice"] == (
        "Not ready after 5 s: another call for these files is still running, and this call's "
        "deadline_s ran out while it waited for that call to end, so it checked and placed "
        "nothing. This call took 5 s. Call again to keep waiting (each call waits up to the "
        "deadline_s you give it, at most about 150 s). This call's time is not counted toward "
        "your time_limit_s."
    )
    assert not fed.rules and running.total() == total_before and running.waiting == 0
