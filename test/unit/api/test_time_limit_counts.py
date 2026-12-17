"""A count's lifetime and its memory (the external review of design/22, its two MAJOR findings on
`_clock_done` and on memory).

- A count is never dropped while another call is still running on it: a ready answer from one
  call, beside another still waiting, would lose the other's time, and a call begun meanwhile
  would start a fresh count.
- A count keeps at most MAX_COUNT_FILES file ids, and all counts together at most
  MAX_CLOCK_FILES, even when one count is all there is; its finished intervals older than any
  call that may still overlap them are folded into one number.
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


def _count(ids: set[str], start: float, token: int, now: float | None = None) -> readiness._Clock:
    return readiness._clock_for(ids, start, token, start if now is None else now)[0]


def test_a_ready_answer_never_drops_a_count_with_another_call_running() -> None:
    """Calls 1 and 2 run at once on {a, b}; call 1 answers ready first. The count stays, so
    call 2's time is kept on it, and a call begun meanwhile joins it."""
    one = _count({"a", "b"}, 0.0, 1)
    _count({"a", "b"}, 0.0, 2)
    readiness._clock_done(one, 1, 0.0, 10.0, ready_ids={"a", "b"})

    assert one in readiness._clocks and readiness._clock_of["a"] is one
    three = _count({"a"}, 12.0, 3)
    assert three is one  # joined, not a fresh count
    readiness._clock_done(one, 2, 0.0, 20.0)
    readiness._clock_done(one, 3, 12.0, 25.0)
    assert one.waited(30.0) == 25.0 and one.calls == 3
    # with no call running, a ready answer about every file ends it
    four = _count({"a", "b"}, 30.0, 4)
    readiness._clock_done(four, 4, 30.0, 31.0, ready_ids={"a", "b"})
    assert readiness._clocks == [] and readiness._clock_of == {}


def test_a_count_folds_its_old_intervals_into_one_number() -> None:
    """Fifty calls of 1 s, 200 s apart (never idle 15 minutes): the intervals no running or
    later call can overlap are folded, so the count keeps a few, and its total is the same."""
    t = 0.0
    count = None
    for k in range(50):
        count = _count({"f0"}, t, k)
        readiness._clock_done(count, k, t, t + 1)
        t += 200
    assert count is not None
    assert len(count.done) <= 2
    assert count.waited(t) == 50.0


def test_folding_keeps_what_a_running_call_may_still_overlap() -> None:
    """Call 1 [0, 100] and call 2, begun at 50, still running when call 1 ends: call 1's
    interval is not folded while call 2 may overlap it, so the two are counted once."""
    count = _count({"f0"}, 0.0, 1)
    _count({"f0"}, 50.0, 2, now=60.0)
    readiness._clock_done(count, 1, 0.0, 100.0)
    readiness._clock_done(count, 2, 50.0, 1200.0)
    assert count.waited(5000.0) == 1200.0


def test_a_count_keeps_at_most_max_count_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """The review's case: extents that share one anchor file, each with new files, join one
    count; it keeps the latest call's files, never more than MAX_COUNT_FILES, and the map of
    all counts never more than MAX_CLOCK_FILES, though it is the one count there is."""
    monkeypatch.setattr(readiness, "MAX_COUNT_FILES", 6, raising=False)
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 100)
    for k in range(10):
        ids = {"f0", *(f"b{k}_{i}" for i in range(5))}
        count = _count(ids, float(k), k)
        readiness._clock_done(count, k, float(k), k + 0.5)
        assert len(count.files) <= 6 and len(readiness._clock_of) <= 6
        assert ids <= count.files  # the latest call's files are kept


def test_one_count_never_grows_past_max_clock_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(readiness, "MAX_CLOCK_FILES", 8)
    for k in range(10):
        ids = {"f0", *(f"b{k}_{i}" for i in range(5))}
        count = _count(ids, float(k), k)
        readiness._clock_done(count, k, float(k), k + 0.5)
        assert len(readiness._clock_of) <= 8


@pytest.mark.asyncio
async def test_a_cancelled_call_ends_on_its_count(fed: Fed, clock: Clock) -> None:
    """A call cancelled while it waits: its time is counted, and it is not left running."""
    fed.add("a.nc", 100, owner="half")

    def cancel(n: int) -> None:
        if n == 2:
            raise asyncio.CancelledError

    clock.after_sleep = cancel
    with pytest.raises(asyncio.CancelledError):
        await readiness.ensure_readiness(extent(), 150, 300)

    (count,) = readiness._clocks
    assert count.running == {} and count.waited(clock.now + 100) == 10.0
