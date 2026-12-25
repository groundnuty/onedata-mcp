"""What to do next, right after `ready`, where waiting may still bring the data (M-72, design/42).

Ministral and Gemma E4B answered the user after one call, in 8 of 8 trials each, though the task set
no limit and the end of `advice` said to call again. Told to go on, Ministral then went past every
limit that a task did set, so the answer also counts what is left of the usual limits. The one thing
that must hold is that no deadline_s given here, with its confirmation, passes the limit it is given
for; where that cannot be known, none is given.
"""

from __future__ import annotations

import re

import pytest
from fastmcp import Client, FastMCP
from mcp.server.session import ServerSession

from onedata_mcp.api import readiness
from onedata_mcp.api.readiness import (
    ENSURE_GRACE_S,
    LIMITS_MIN,
    _left_of_limit,
    _next_step,
    check_readiness,
)
from onedata_mcp.modules import readiness as wrapper
from onedata_mcp.session_memory import SessionMemory
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import CALL_AGAIN, Clock, Fed, extent

_env = base._env
clock = base.clock
fed = base.fed

GO_ON = (
    "do not answer the user yet. Call ensure_readiness again: with no time limit in your task, "
    "with the same inputs; with a limit, with deadline_s set to what left_of_limit says."
)
STOP = "stop now and report which files are not ready and why."


@pytest.fixture
def memory() -> SessionMemory:
    return SessionMemory()


async def ensure(memory: SessionMemory | None, deadline_s: int = 150, **item) -> dict:
    return await readiness.ensure_readiness(extent(**item), deadline_s, memory=memory)


def whole_advice(result: dict) -> bool:
    return "left_of_limit" not in result and result["advice"].endswith(CALL_AGAIN)


# --- what is said ---------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_next_step_and_what_is_left_come_right_after_ready(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    fed.add("a.nc", 100, owner="half")

    first, second = [await ensure(memory) for _ in range(2)]

    assert list(first)[:4] == ["ready", "next_step", "left_of_limit", "data_ready"]
    assert first["next_step"] == (
        "If your task allows 2 minutes of waiting or less, that is used up: "
        f"{STOP} Otherwise not finished: {GO_ON}"
    )
    assert first["left_of_limit"] == {
        "1 minute": "nothing",
        "2 minutes": "nothing",
        "3 minutes": "deadline_s 10",
        "4 minutes": "deadline_s 70",
        "5 minutes": "deadline_s 130",
        **{f"{m} minutes": "deadline_s 150" for m in (10, 15, 20, 30, 60)},
    }
    assert second["next_step"].startswith("If your task allows 5 minutes of waiting or less,")
    assert [m for m, v in second["left_of_limit"].items() if v == "nothing"][-1] == "5 minutes"
    # said once: the advice keeps the facts, and no longer says when to call again or to stop
    for answer in (first, second):
        assert not re.search(r"call again|stop and report|If your task", answer["advice"])


@pytest.mark.asyncio
async def test_after_a_short_call_no_limit_is_used_up(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    fed.add("a.nc", 100, owner="half")
    answer = await ensure(memory, 20)
    assert answer["next_step"] == f"Not finished: {GO_ON}"
    assert answer["left_of_limit"]["1 minute"] == "deadline_s 20"


@pytest.mark.parametrize("cap", [150.0, 60.0, 3.0])
def test_no_deadline_given_passes_its_limit_with_its_confirmation(cap: float) -> None:
    for used in range(0, 3700):
        left = _left_of_limit(used, cap)
        assert len(left) == len(LIMITS_MIN)
        for minutes, said in zip(LIMITS_MIN, left.values(), strict=True):
            if said == "nothing":
                assert minutes * 60 - used - ENSURE_GRACE_S < readiness.LEAST_WAIT_S
                continue
            deadline_s = int(said.removeprefix("deadline_s "))
            assert 1 <= deadline_s <= cap
            assert used + deadline_s + ENSURE_GRACE_S <= minutes * 60


def test_the_limits_named_as_used_up_are_those_with_nothing_left() -> None:
    for used in range(0, 3700, 7):
        spent = [m for m, v in _left_of_limit(used, 150.0).items() if v == "nothing"]
        step = _next_step(used)
        named = re.match(r"If your task allows (.+?) of waiting or less", step)
        assert (named[1] if named else None) == (spent[-1] if spent else None)


# --- where what is left cannot be told -----------------------------------------------------------


@pytest.mark.asyncio
async def test_without_a_session_the_answer_is_the_one_from_before(fed: Fed, clock: Clock) -> None:
    """What was waited before this call is not known, so neither is what is left of a limit. Told
    to go on all the same, Ministral and Gemma passed a four-minute limit in every next message: a
    limit that the user set comes first."""
    fed.add("a.nc", 100, owner="half")
    for _ in range(2):
        answer = await ensure(None)
        assert whole_advice(answer)
        assert list(answer)[:2] == ["ready", "data_ready"] and "next_step" not in answer


@pytest.mark.asyncio
async def test_a_server_without_sessions_answers_as_before_too(
    fed: Fed, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It makes a session object for every request, and that one has seen this call alone."""
    fed.add("a.nc", 100, owner="half")
    mcp = FastMCP(name="onedata-mcp-test")
    wrapper.register_module(mcp)
    arguments = {"deadline_s": 20, "extent": extent()}
    async with Client(mcp) as client:
        opened = (await client.call_tool("ensure_readiness", arguments)).structured_content
        monkeypatch.setattr(ServerSession, "client_params", None)  # as stateless HTTP leaves it
        never = (await client.call_tool("ensure_readiness", arguments)).structured_content
    assert "next_step" in opened and "left_of_limit" in opened
    assert "next_step" not in never and "waited_in_all" not in never and whole_advice(never)


@pytest.mark.asyncio
async def test_what_is_left_follows_the_same_sum_as_the_time_waited(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """Calls for any of these files, however they ended; a call for others only is not of it."""
    fed.add("a.nc", 100, owner="half")
    fed.add("b.nc", 100, owner="half")
    await ensure(memory, 60, files=["b.nc"])
    alone = await ensure(memory, 60, files=["a.nc"])
    assert alone["left_of_limit"]["5 minutes"] == "deadline_s 150"
    assert alone["left_of_limit"]["3 minutes"] == "deadline_s 100"
    both = await ensure(memory, 60)
    assert both["waited_in_all"] == "3 minutes"
    assert both["left_of_limit"]["5 minutes"] == "deadline_s 100"
    assert both["next_step"].startswith("If your task allows 3 minutes of waiting or less,")


# --- where there is no step to give --------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_step_where_waiting_cannot_bring_the_data_or_an_item_did_not_resolve(
    fed: Fed, clock: Clock, memory: SessionMemory
) -> None:
    """With the same inputs a name that does not exist never resolves."""
    fed.add("a.nc", 100, owner="half")
    unresolved = await ensure(memory, 20, files=["a.nc", "no-such.nc"])
    assert "next_step" not in unresolved and whole_advice(unresolved)

    fed.add("b.nc", 100, owner="full")
    fed.failed.add(base.OWNER)
    fed.online[base.OWNER] = False
    down = await ensure(memory, 20, files=["b.nc"])
    assert "unreachable" in down["not_ready"] and "next_step" not in down


@pytest.mark.asyncio
async def test_check_readiness_gives_no_step(fed: Fed, clock: Clock) -> None:
    fed.add("a.nc", 100, owner="half")
    answer = await check_readiness(extent())
    assert answer["ready"] is False
    assert "next_step" not in answer and "left_of_limit" not in answer


def test_the_step_names_no_tool_but_the_one_that_answers() -> None:
    texts = [_next_step(used) for used in (0, 150, 300)]
    texts.append(readiness.LEFT_FACTS)
    for name in (ALL_KNOWN | FLAG_GATED) - {"ensure_readiness"}:
        assert not any(name in text for text in texts), name
