"""`time_limit_s` as a cap on each call only (design/22, "The fallback").

Server-side accounting of a task's limit across calls drew a blocking finding in each of four
reviews, the last on an absolute end per file. So `time_limit_s` now bounds each call, besides
`deadline_s` and the operator's cap, and nothing else: the tool keeps no state across calls, and
an answer says nothing of a limit spent. The limit on the whole wait is the caller's to keep;
whether agents keep it is phase B's to measure.
"""

from __future__ import annotations

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import (
    WRITTEN_2,
    Clock,
    Fed,
    _being_written,
    _land_complete,
    ensure_limited,
    extent,
)

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed

GO_AHEAD_LIMITED_150 = (
    " Call again to keep waiting (each call waits up to the deadline_s or the time_limit_s you "
    "give it, whichever is less, at most about 150 s, then takes up to 20 s more to confirm)."
)


def _posted(fed: Fed, since: int) -> list[tuple[str, str]]:
    """The holds placed (QoS requirements created) after request number `since`."""
    return [(m, p) for m, p in fed.requests[since:] if m == "POST" and "qos" in p]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("deadline_s", "limit_s", "cap_env", "bound"),
    [(150, 60, None, 60), (30, 60, None, 30), (150, 60, "40", 40), (150, 300, None, 150)],
)
async def test_a_call_waits_the_least_of_deadline_s_the_limit_and_the_cap(
    fed: Fed,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
    deadline_s: int,
    limit_s: int,
    cap_env: str | None,
    bound: int,
) -> None:
    """The provider's id, the resolving, the placing and the polls all run within
    min(deadline_s, cap, time_limit_s) from the call's start."""
    if cap_env is not None:
        monkeypatch.setenv(readiness.MAX_WAIT_ENV, cap_env)
    fed.add("a.nc", 100, owner="half")
    seen: list[float] = []
    real_id, real_resolve = readiness._local_id_within, readiness._resolve

    async def id_within(until: float) -> str:
        seen.append(until)
        return await real_id(until)

    async def resolve(run, items):  # noqa: ANN001, ANN202
        seen.append(run.deadline)
        return await real_resolve(run, items)

    monkeypatch.setattr(readiness, "_local_id_within", id_within)
    monkeypatch.setattr(readiness, "_resolve", resolve)
    t0 = clock.now

    result, took = await ensure_limited(clock, deadline_s=deadline_s, time_limit_s=limit_s)

    assert seen == [t0 + bound, t0 + bound] and took == bound
    assert "time_limit" not in result


@pytest.mark.asyncio
async def test_rens_calls_each_wait_their_own_bound_and_no_total_is_kept(
    fed: Fed, clock: Clock
) -> None:
    """Gemma's REn shape: three calls of deadline_s 150 with time_limit_s 300. Each waits 150 s:
    the tool keeps no total, so it stops none of them (the limit on the whole wait is the
    agent's, design/22's fallback). Each answer is the go-ahead with the bound kept, and says
    nothing of a limit spent or left."""
    _being_written(fed)
    _land_complete(fed, clock)

    for _ in range(3):
        result, took = await ensure_limited(clock)
        assert took == 150 and "time_limit" not in result
        assert result["advice"] == (
            WRITTEN_2.format(s=150) + " This call took 150 s." + GO_AHEAD_LIMITED_150
        )


@pytest.mark.asyncio
async def test_no_cross_call_state_a_call_after_the_limit_waits_and_places(
    fed: Fed, clock: Clock
) -> None:
    """A call made after its task's limit has passed is a call like any other: it waits its own
    least bound and places the holds it lacks."""
    a = fed.add("a.nc", 100, owner="half")
    b = fed.add("b.nc", 100, owner="half")
    await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel])
    clock.now += 200  # well past the task's 100 s
    before = len(fed.requests)

    late, took = await ensure_limited(clock, deadline_s=150, time_limit_s=100, files=[a.rel, b.rel])

    assert took == 100 and len(_posted(fed, before)) == 1  # b's hold; a's is held already
    assert late["held"]["files"] == 2 and "hold_failed" not in late
    assert "time_limit" not in late and "spent" not in late["advice"]


@pytest.mark.asyncio
async def test_with_no_limit_the_go_ahead_says_deadline_s_alone(fed: Fed, clock: Clock) -> None:
    """V7's brief sets no limit: every call waits its whole deadline_s, and the go-ahead names
    deadline_s alone."""
    _being_written(fed)
    _land_complete(fed, clock)

    for _ in range(3):
        result, took = await ensure_limited(clock, time_limit_s=None)
        assert took == 150 and "time_limit" not in result
        assert result["advice"] == (
            WRITTEN_2.format(s=150) + " This call took 150 s. Call again to keep waiting (each "
            "call waits up to the deadline_s you give it, at most about 150 s, then takes up to "
            "20 s more to confirm)."
        )


@pytest.mark.parametrize("bad", [0, -5, readiness.MAX_DEADLINE_S + 1, True, 1.5, "300"])
@pytest.mark.asyncio
async def test_time_limit_must_be_a_whole_number_of_seconds(bad: object) -> None:
    with pytest.raises(ValueError, match="time_limit_s must be an integer from 1 to"):
        await readiness.ensure_readiness(extent(), 150, bad)  # type: ignore[arg-type]
