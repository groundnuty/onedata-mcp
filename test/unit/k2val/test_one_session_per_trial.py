"""One trial's client session in the in-process harness (design/42).

The API legs call one app, in process, for every trial of a run, with no MCP session, so the server
could not tell two trials apart. `RecordingApp`, which the runner makes for each trial, is the
session: what the server remembers (the waiting added up, the files written) is that trial's alone.
"""

from __future__ import annotations

import pytest
from fastmcp import Context, FastMCP

from benchmark.k2val.recording import RecordingApp
from onedata_mcp.session_memory import SESSION_MEMORY, session_memory
from test.unit.k2val.file_tool_support import result_of
from test.unit.k2val.test_readiness_scenarios import _by_dates, _dir_of, _trial, ready_tools
from test.unit.k2val.test_readiness_scenarios import writer_holds as writer_holds

__all__ = ["ready_tools", "writer_holds"]


@pytest.fixture
def app() -> FastMCP:
    mcp = FastMCP(name="counts-calls")

    @mcp.tool
    async def count(ctx: Context) -> int:
        memory = session_memory(ctx)
        calls = (memory.get("calls", 0.0) or 0) + 1
        memory.put("calls", calls, 0.0)
        return calls

    return mcp


@pytest.mark.asyncio
async def test_a_trial_never_sees_what_another_one_did(app: FastMCP) -> None:
    allowed = frozenset({"count"})
    one, two = RecordingApp(app, allowed=allowed), RecordingApp(app, allowed=allowed)

    async def count(trial: RecordingApp) -> int:
        return (await trial.call_tool("count", {})).structured_content["result"]

    assert [await count(one), await count(one)] == [1, 2]
    assert await count(two) == 1  # beside the first, or after it: the same
    assert await count(one) == 3
    assert SESSION_MEMORY.get() is None  # and nothing is left behind for a call outside a trial


@pytest.mark.asyncio
async def test_ren_s_second_call_says_the_sum_and_the_trial_passes_on_an_answer_that_cites_it(
    cfg, api, fed, clock, tmp_path, ready_tools, writer_holds
) -> None:
    async def model(app, brief_text):
        extent = _by_dates(_dir_of(brief_text))
        for _ in range(2):
            answer = await result_of(app, "ensure_readiness", {"deadline_s": 120, "extent": extent})
        assert answer["waited_in_all"] == "4 minutes"
        assert (
            "Waited for these files so far: 4 minutes (240 s) in all, in 2 calls."
            in (answer["advice"])
        )
        return (
            "Not ready: log_20200102.dat and log_20200104.dat are still being written at their "
            "owner; the other three are here. I waited 4 minutes (240 s) in all, in 2 calls."
        )

    art = await _trial(cfg, api, clock, tmp_path, ready_tools, "REn", model)

    assert art.outcome == "PASS", art.oracle_diagnosis
