"""How long a session's calls of ensure_readiness waited in all (M-71, design/42).

A task may limit its whole waiting, and one call waits at most 150 s, so the model has to add up.
Gemma waited 451 s of 300 in all 32 stored trials; told the sum, "5 minutes (301 s)", it stopped.
The server states the sum from the second call on, and limits nothing by it. It counts every call of
the session for any of these files, as a user's "no more than five minutes in all" would: also one
that asked for more files or fewer, that failed or that the client gave up (the review: counting
only calls for exactly the same files told less than was waited). A time that calls share counts
once, another session's calls and other files' never, nor what lies before a long pause.
"""

from __future__ import annotations

import asyncio
from itertools import pairwise

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import readiness
from onedata_mcp.api.readiness import (
    WAIT_KEPT_S,
    FileInfo,
    _in_minutes,
    _note_call,
    _waited,
    _waited_so_far,
)
from onedata_mcp.modules import readiness as wrapper
from onedata_mcp.session_memory import SessionMemory
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import CALL_AGAIN, SPACE, Clock, Fed, extent

_env = base._env
clock = base.clock
fed = base.fed


@pytest.fixture
def memory() -> SessionMemory:
    return SessionMemory()


async def ensure(memory: SessionMemory | None, deadline_s: int = 150, **item) -> dict:
    return await readiness.ensure_readiness(extent(**item), deadline_s, memory=memory)


# a first not-ready answer's fields: `next_step` and `left_of_limit` are test_next_step.py's
FIELDS = ["ready", "next_step", "left_of_limit", "data_ready", "resolved_files", "ready_files"]
FIELDS += ["bytes", "bytes_local", "not_ready", "unresolved", "advice", "waited_s", "held"]
FACTS = (
    "This call took 150 s. A call waits up to the deadline_s you give it, at most about 150 s, "
    "then takes up to 20 s more to confirm. For a limit that left_of_limit does not list, take the "
    "next shorter one that it lists."
)


def says_nothing(result: dict) -> bool:
    return "waited_in_all" not in result and "Waited for these files" not in result["advice"]


# --- what is said ---------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_second_call_for_the_same_files_says_how_long_was_waited_in_all(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """The words probed (design/42), before "This call took", and the field last."""
    fed.add("a.nc", 100, owner="half")

    first, second, third = [await ensure(memory) for _ in range(3)]

    assert says_nothing(first)
    assert list(first) == FIELDS
    assert second["advice"] == (
        "Not ready after 150 s: 1 file is still being written at its owner. "
        "Waited for these files so far: 5 minutes (300 s) in all, in 2 calls. " + FACTS
    )
    assert second["waited_in_all"] == "5 minutes" and list(second) == [*FIELDS, "waited_in_all"]
    assert third["waited_in_all"] == "7.5 minutes"
    assert "so far: 7.5 minutes (450 s) in all, in 3 calls. This call took" in third["advice"]
    assert third["waited_s"] == 150  # a later call waits as the first did: nothing is limited


@pytest.mark.parametrize(
    ("seconds", "said"),
    [
        (12, "12 s"),
        (30, "30 s"),  # half minutes from one minute up
        (54, "54 s"),
        (55, "1 minute"),
        (65, "1 minute"),
        (66, "66 s"),
        (85, "1.5 minutes"),
        (106, "106 s"),
        (150, "2.5 minutes"),
        (295, "5 minutes"),
        (301, "5 minutes"),
        (305, "5 minutes"),
        (306, "306 s"),
        (341, "341 s"),
        (451, "7.5 minutes"),
        (3600, "60 minutes"),
    ],
)
def test_a_time_near_a_half_minute_is_given_in_minutes(seconds: int, said: str) -> None:
    assert _in_minutes(seconds) == said


@pytest.mark.asyncio
async def test_without_a_session_the_answers_are_as_before(fed: Fed, clock: Clock) -> None:
    fed.add("a.nc", 100, owner="half")
    for _ in range(3):
        answer = await ensure(None)
        assert says_nothing(answer)
        assert answer["advice"] == (
            "Not ready after 150 s: 1 file is still being written at its owner. "
            "This call took 150 s. " + CALL_AGAIN
        )


@pytest.mark.asyncio
async def test_two_sessions_are_never_added_up(fed: Fed, clock: Clock) -> None:
    fed.add("a.nc", 100, owner="half")
    one, two = SessionMemory(), SessionMemory()
    assert says_nothing(await ensure(one)) and says_nothing(await ensure(two))
    assert (await ensure(one))["waited_in_all"] == "5 minutes"
    assert (await ensure(two))["waited_in_all"] == "5 minutes"


@pytest.mark.asyncio
async def test_the_mcp_tool_counts_for_each_client_apart(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    fed.add("a.nc", 100, owner="half")
    mcp = FastMCP(name="onedata-mcp-test")
    wrapper.register_module(mcp)
    arguments = {"deadline_s": 150, "extent": extent()}

    async def call(client: Client) -> dict:
        return (await client.call_tool("ensure_readiness", arguments)).structured_content

    async with Client(mcp) as one, Client(mcp) as two:
        assert says_nothing(await call(one)) and says_nothing(await call(two))
        assert (await call(one))["waited_in_all"] == "5 minutes"
    bare = [(await mcp.call_tool("ensure_readiness", arguments)) for _ in range(2)]
    assert all(says_nothing(r.structured_content) for r in bare)  # no session: nothing is told
    schema = next(t for t in await mcp.list_tools() if t.name == "ensure_readiness").parameters
    assert list(schema["properties"]) == ["deadline_s", "extent"]  # nothing new is published


# --- whose calls count ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_files_count_as_resolved_not_as_written(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    fed.add("logs/log_20200101.dat", 100, owner="half")
    fed.add("logs/log_20200102.dat", 100, owner="half")

    await ensure(memory, files=["log_20200102.dat", "logs/log_20200101.dat"])
    again = await ensure(memory, date_ranges=["2020-01-01/2020-01-05"])

    assert again["waited_in_all"] == "5 minutes"


@pytest.mark.asyncio
async def test_a_call_for_more_files_or_fewer_counts_and_one_for_others_does_not(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """A model drops the files that are ready, or finds that the dataset grew: it is the same
    wait."""
    for name in ("a.nc", "b.nc"):
        fed.add(name, 100, owner="half")

    await ensure(memory)
    fewer = await ensure(memory, files=["a.nc"])
    assert "Waited for these files so far: 5 minutes (300 s) in all, in 2 calls." in fewer["advice"]
    other = await ensure(memory, files=["b.nc"])
    assert "5 minutes (300 s) in all, in 2 calls." in other["advice"]  # not the call for a.nc alone
    fed.add("c.nc", 100, owner="half")
    assert says_nothing(await ensure(memory, files=["c.nc"]))
    assert "10 minutes (600 s) in all, in 4 calls" not in other["advice"]
    assert "in 5 calls" in (await ensure(memory))["advice"]  # any of the three


@pytest.mark.asyncio
async def test_nothing_is_said_where_an_item_did_not_resolve(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """ "These files" would leave out what the answer has just named. The calls count all the same:
    they waited for the files that did resolve."""
    fed.add("a.nc", 100, owner="half")
    for _ in range(2):
        assert says_nothing(await ensure(memory, files=["a.nc", "no-such.nc"]))
    assert "in 3 calls" in (await ensure(memory, files=["a.nc"]))["advice"]


@pytest.mark.asyncio
async def test_nothing_is_said_where_waiting_cannot_bring_the_data(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """No "This call took" there either: the owner is down, and no call again is spoken of."""
    fed.add("a.nc", 100, owner="full")
    fed.failed.add(base.OWNER)
    fed.online[base.OWNER] = False
    answers = [await ensure(memory, 20) for _ in range(2)]
    assert "unreachable" in answers[1]["not_ready"] and all(map(says_nothing, answers))


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [asyncio.CancelledError, RuntimeError])
async def test_a_call_that_the_client_gave_up_or_that_failed_counts(
    fed: Fed, clock: Clock, memory: SessionMemory, monkeypatch: pytest.MonkeyPatch, error: type
) -> None:
    """A client whose own time-out is shorter than the wait gives up one call after another."""
    fed.add("a.nc", 100, owner="half")
    real = readiness._sleep

    async def gives_up(seconds: float) -> None:
        await real(seconds)
        if clock.now >= began + 60:
            raise error

    monkeypatch.setattr(readiness, "_sleep", gives_up)
    for _ in range(3):
        began = clock.now
        with pytest.raises(error):
            await ensure(memory)
    monkeypatch.setattr(readiness, "_sleep", real)
    assert "5.5 minutes (330 s) in all, in 4 calls." in (await ensure(memory))["advice"]


@pytest.mark.asyncio
async def test_a_call_refused_before_it_knew_its_files_counts_nowhere(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    fed.add("a.nc", 100, owner="half")
    await ensure(memory)
    with pytest.raises(ValueError):
        await ensure(memory, date_ranges=["not a range"])
    assert "300 s) in all, in 2 calls." in (await ensure(memory))["advice"]


@pytest.mark.asyncio
async def test_a_call_that_ended_with_its_files_ready_waited_too(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """Nothing is said of the waiting in a ready answer; should the data then be written on, all of
    it was waited."""
    f = fed.add("a.nc", 100, owner="half")
    await ensure(memory)
    f.blocks[base.OWNER] = f.blocks[base.LOCAL] = [[0, 100]]
    ready = await ensure(memory)
    assert ready["data_ready"] is True and says_nothing(ready) and "next_step" not in ready

    f.size, f.blocks[base.OWNER] = 200, [[0, 150]]  # the owner writes on
    assert "in 3 calls" in (await ensure(memory))["advice"]


# --- until when -----------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(("pause", "told"), [(WAIT_KEPT_S, True), (WAIT_KEPT_S + 1, False)])
async def test_a_task_that_comes_later_does_not_inherit_the_waiting(
    fed: Fed, clock: Clock, memory: SessionMemory, pause: float, told: bool
) -> None:
    """The pause is from one call's end to the next one's start, and is no waiting itself."""
    fed.add("a.nc", 100, owner="half")
    await ensure(memory)
    await ensure(memory)
    clock.now += pause
    third = await ensure(memory)
    assert ("(450 s) in all, in 3 calls" in third["advice"]) is told
    assert third["left_of_limit"]["5 minutes"] == ("nothing" if told else "deadline_s 130")


@pytest.mark.asyncio
async def test_a_long_wait_is_counted_from_its_first_call_on(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """The pause counts between two calls, not since the first: an unbroken wait stays whole. And a
    call for other files does not bridge a pause."""
    fed.add("a.nc", 100, owner="half")
    fed.add("b.nc", 100, owner="half")
    for _ in range(6):
        last = await ensure(memory, files=["a.nc"])
        clock.now += 60
    assert "15 minutes (900 s) in all, in 6 calls." in last["advice"]
    await ensure(memory, files=["b.nc"])
    assert says_nothing(await ensure(memory, files=["a.nc"]))


# --- calls that overlap ---------------------------------------------------------------------------


def files(*ids: str, state: str = "being_written") -> list[FileInfo]:
    out = [FileInfo(file_id=i, path=f"/{SPACE}/{i}", space_id="s1") for i in ids]
    for f in out:
        f.state = state
    return out


def call(
    memory: SessionMemory, clock: Clock, given: list[FileInfo], start: float, end: float
) -> readiness._Waited | None:
    """What a call from `start` to `end` is told, and its record when it ends."""
    clock.now = end
    told = _waited(memory, given, start, end)
    _note_call(memory, given, start)
    return told


@pytest.mark.parametrize(
    ("calls", "seconds"),
    [
        ([(0, 150), (150, 300)], 300),
        ([(0, 150), (0, 150)], 150),  # side by side
        ([(0, 150), (10, 160)], 160),
        ([(0, 10), (100, 110), (5, 120)], 120),  # one that began in the first and outlasted both
        ([(0, 10), (100, 110), (50, 120)], 80),  # one that began between them
        ([(0, 150), (0, 150), (250, 400)], 300),  # and the pause is no waiting
        ([(100, 150), (0, 160)], 160),  # the first to end was not the first to begin
    ],
)
def test_overlapping_calls_count_once_and_never_more_than_the_time_since_the_first(
    memory: SessionMemory, clock: Clock, calls: list[tuple[float, float]], seconds: int
) -> None:
    assert all(a[1] <= b[1] for a, b in pairwise(calls))  # in the order they end
    told = [call(memory, clock, files("a", "b"), s, e) for s, e in calls]
    assert [t.calls for t in told] == list(range(1, len(calls) + 1))
    assert told[-1].seconds == seconds
    for n, said in enumerate(told, 1):
        assert said.seconds <= calls[n - 1][1] - min(s for s, _ in calls[:n])


@pytest.mark.asyncio
async def test_two_calls_at_once_and_one_after_them(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """Whichever ends first says nothing: the other has not ended, and may yet find the files
    ready. No call of the session is told more than the time since the first began."""
    fed.add("a.nc", 100, owner="half")
    began = clock.now

    both = await asyncio.gather(ensure(memory, 60), ensure(memory, 60))
    since = clock.now - began
    after = await ensure(memory, 60)

    assert sorted(map(says_nothing, both)) == [False, True]
    (told,) = [r["advice"] for r in both if not says_nothing(r)]
    assert f"({since:.0f} s)" in told or f"so far: {since:.0f} s in all, in 2 calls" in told
    assert "in 3 calls" in after["advice"]


def test_the_order_of_the_files_does_not_matter_and_none_is_no_set(
    memory: SessionMemory, clock: Clock
) -> None:
    call(memory, clock, files("a", "b"), 0, 10)
    again = call(memory, clock, files("b", "a"), 10, 20)
    assert _waited_so_far(again.seconds, again.calls).endswith("20 s in all, in 2 calls.")
    assert call(memory, clock, [], 20, 30) is None
    assert len({id(c.files) for c in memory.get(readiness._CALLS, None, 20)}) == 1  # one set kept


def test_the_calls_remembered_are_bounded(memory: SessionMemory, clock: Clock) -> None:
    for n in range(readiness.MAX_CALLS + 5):
        told = call(memory, clock, files("a"), n, n + 1)
    assert told.calls == readiness.MAX_CALLS + 1
