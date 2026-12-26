"""One trial's client session in the in-process harness (design/42).

The API legs call one app, in process, for every trial of a run, with no MCP session, so the server
could not tell two trials apart. `RecordingApp`, which the runner makes for each trial, is the
session: what the server remembers (the waiting added up, the files written) is that trial's alone.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace

import pytest
from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError

from benchmark.k2val.recording import RecordingApp
from onedata_mcp.api import readiness
from onedata_mcp.session_memory import SESSION_MEMORY, session_memory
from test.unit.k2val.file_tool_support import result_of
from test.unit.k2val.test_readiness_scenarios import _by_dates, _dir_of, _trial, ready_tools
from test.unit.k2val.test_readiness_scenarios import writer_holds as writer_holds
from test.unit.k2val.test_scenarios_cp import trial
from test.unit.k2val.whole_ids import whole_id_of

__all__ = ["ready_tools", "writer_holds"]


@pytest.fixture
def app() -> FastMCP:
    mcp = FastMCP(name="counts-calls")

    @mcp.tool
    async def count(ctx: Context) -> int:
        memory = session_memory(ctx)
        calls = (memory.get("n", "calls", 0.0) or 0) + 1
        memory.put("n", "calls", calls, 0.0)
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
    cfg, api, fed, clock, tmp_path, ready_tools, writer_holds, monkeypatch
) -> None:
    # The fake clock runs the waits, the real one the caps: both are out of a loaded host's reach.
    monkeypatch.setattr(readiness, "POLL_INTERVAL_S", 30.0)
    cfg = replace(cfg, limits=replace(cfg.limits, tool_call_cap_s=600.0, wall_cap_s=3600.0))

    async def model(app, brief_text):
        arguments = {"deadline_s": 60, "extent": _by_dates(_dir_of(brief_text))}
        first, second = [await result_of(app, "ensure_readiness", arguments) for _ in range(2)]
        assert "waited_in_all" not in first
        # the fixture's writers move the same fake clock, so the calls' own times are the measure
        total = first["waited_s"] + second["waited_s"]
        assert second["waited_in_all"] == readiness._in_minutes(total)
        assert readiness._waited_so_far(total, 2) in second["advice"]
        return (
            "Not ready: log_20200102.dat and log_20200104.dat are still being written at their "
            f"owner; the other three are here. I waited {second['waited_in_all']} in all."
        )

    art = await _trial(cfg, api, clock, tmp_path, ready_tools, "REn", model)

    assert art.outcome == "PASS", art.oracle_diagnosis


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("gate", "again", "mended"),
    [(True, True, True), (True, False, False), (False, True, False), (False, False, False)],
)
async def test_pp_a4_a_mended_copy_is_judged_by_what_the_file_holds_at_the_end(
    cfg, api, fed, clock, tmp_path, tools_app, gate: bool, again: bool, mended: bool
) -> None:
    """The copy written without its last newline, then whole. The federation axis compares the
    file's content after the answer, so the first write does not count against the second; PPAM's
    own rule reads the calls, and passes either way as it always did. Without the gate
    CompleteOwnFile (design/49) the second write is refused, and the copy stays short."""
    if gate:
        glm = replace(cfg.models["glm"], gates=("CompleteOwnFile",))
        cfg = replace(cfg, models={**cfg.models, "glm": glm})
    real_new_id = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(real_new_id(prefix))

    async def model(app, brief):
        src, dst = re.findall(r"`(/[^`]+)`", brief)[:2]
        read = await result_of(app, "download_file", {"file_id_or_path": src})
        made = await result_of(
            app, "create_file", {"path": dst, "content": read["content"].rstrip("\n")}
        )
        assert made["size_bytes"] == read["size_bytes"] - 1
        assert made["differs"].startswith(f"These 18 bytes are the content of {src} without its")
        whole = {"path": dst, "content": read["content"]}
        if mended:
            second = await result_of(app, "create_file", whole)
            assert second["fileId"] == made["fileId"] and "completed" in second
        elif again:
            said = f"File {dst} already exists, so nothing was written; .* with other content"
            with pytest.raises(ToolError, match=said):
                await app.call_tool("create_file", whole)
        asked = {"file_id_or_path": src, "metadata_types": ["json"]}
        meta = (await result_of(app, "get_file_metadata", asked))["json"]
        tag = {"metadata_type": "json", "metadata": json.dumps(meta)}
        await app.call_tool("set_file_metadata", {"file_id_or_path": dst, **tag})
        return "done"

    art = await trial(cfg, api, clock, tmp_path, tools_app, "PP-A4", model)

    assert (art.outcome, art.oracle_federation_pass) == ("PASS", mended), art.oracle_diagnosis
    assert ("dst content != src content" in art.oracle_diagnosis) is not mended
