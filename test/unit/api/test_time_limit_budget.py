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
    """BLOCKING 1.2: a provider whose answers come slowly (40 s for its configuration); the
    call is the first of its count, so it never says it did not wait."""
    _being_written(fed)
    fed.route_latency["config"] = 40.0

    result, took = await call(clock, deadline_s=150, time_limit_s=10)

    assert DID_NOT_WAIT not in result["advice"]
    assert not fed.rules  # nothing placed past the limit


@pytest.mark.asyncio
async def test_a_call_whose_count_is_joined_while_it_waits_stops_at_the_limit(
    fed: Fed, clock: Clock
) -> None:
    """BLOCKING 2, the review's scenario: counts A (a.nc) and B (b.nc) have 100 s each. Call 3,
    on a.nc (deadline_s 150, time_limit_s 250), is waiting when another call joins A and B
    (200 s); call 3 must stop when the joined total reaches 250 s, not wait its 150 s."""
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    await call(clock, deadline_s=100, time_limit_s=None, files=[a.rel])
    await call(clock, deadline_s=100, time_limit_s=None, files=[b.rel])

    first = clock.sleeps + 1  # the clock counts the sleeps of every call so far

    def join(n: int) -> None:
        if n == first:  # five seconds into call 3: a call on both files joins the counts, ends
            joined = readiness._clock_for({a.fid, b.fid}, clock.now, 4, clock.now)[0]
            readiness._clock_done(joined, 4, clock.now, clock.now)

    clock.after_sleep = join
    third, took = await call(clock, deadline_s=150, time_limit_s=250, files=[a.rel])

    (count,) = readiness._clocks
    assert count.waited(clock.now) <= 250 + readiness.ENSURE_GRACE_S
    assert took <= 50 + readiness.ENSURE_GRACE_S
    assert third["time_limit"]["spent"] is True


@pytest.mark.asyncio
async def test_a_call_beside_one_that_registered_late_stops_at_the_limit(
    fed: Fed, clock: Clock
) -> None:
    """BLOCKING 2, its second case: a call that began earlier registers on the count (its slow
    resolve done) while this one waits; its time up to now counts, so this one stops sooner."""
    a = fed.add("a.nc", 100, owner="half")

    def late(n: int) -> None:
        if n == 1:  # a call that began 100 s ago joins now, and is still running
            (count,) = readiness._clocks
            count.running[77] = clock.now - 100

    clock.after_sleep = late
    result, took = await call(clock, deadline_s=150, time_limit_s=120, files=[a.rel])

    assert took <= 20 + readiness.POLL_INTERVAL_S
    assert result["time_limit"]["spent"] is True
