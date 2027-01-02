"""`--offer` with names of tools and of sets (design/72): every scenario offers the server's list
under that ONEDATA_MCP_TOOLS, and every model is given the server's notice of what is off. No
federation, no model."""

from __future__ import annotations

import argparse
from dataclasses import replace
from types import SimpleNamespace

import pytest

from benchmark.k2val import offer
from benchmark.k2val.mcp_http import shim
from benchmark.k2val.offer import ALL, SCENARIO
from benchmark.k2val.runner import run_trial
from benchmark.k2val.scenarios import SCENARIOS
from onedata_mcp import tool_sets
from onedata_mcp.tool_maturity import FLAG_GATED
from test.unit.k2val.task_support import own_server
from test.unit.k2val.test_runner import make_deps


@pytest.fixture(scope="module")
def reading() -> offer.DefaultList:
    """The harness's own server under `reading` (a real process, offline)."""
    return offer.take_default_list(own_server(), "reading")


def test_the_values_of_offer() -> None:
    assert offer.offer_value(SCENARIO) == SCENARIO and offer.offer_value(ALL) == ALL
    # one order, so that a resumed run is the same run
    assert offer.offer_value("placement, files") == offer.offer_value("files,placement")
    assert offer.offer_value("files,get_transfer") == "files,get_transfer"
    for wrong in ("some", "files,nope", " , ", ""):
        with pytest.raises(argparse.ArgumentTypeError, match="files, placement, readiness"):
            offer.offer_value(wrong)


def test_a_selection_is_the_servers_list_under_it(cfg, reading) -> None:
    assert reading.tools == tool_sets.READING - FLAG_GATED
    assert reading.notice.startswith(tool_sets.NOTICE_OPENS) and "deleting files" in reading.notice
    chosen = replace(cfg, default_list=reading)
    assert offer.mode_of(chosen) == "reading"
    record = offer.run_record(chosen)
    assert record["mode"] == "reading" and record["notice"] == reading.notice
    assert offer.system_prompt_with(chosen, "Do it.") == f"Do it.\n\n{reading.notice}"


def test_the_other_modes_keep_the_system_prompt(cfg, reading) -> None:
    assert offer.system_prompt_with(cfg, "Do it.") == "Do it."
    whole = replace(cfg, default_list=replace(reading, select="", notice=""))
    assert offer.mode_of(whole) == ALL and offer.system_prompt_with(whole, "Do it.") == "Do it."
    assert "notice" not in offer.run_record(whole)


def test_a_scenario_of_a_tool_that_the_selection_lacks_is_not_refused(cfg, reading) -> None:
    """It shows what a model does without the tool."""
    copying = [SCENARIOS["CP"]]
    assert offer.refuse_scenarios(replace(cfg, default_list=reading), copying) is None
    as_by_default = replace(cfg, default_list=replace(reading, select=""))
    assert "copy_file" in (offer.refuse_scenarios(as_by_default, copying) or "")


@pytest.mark.parametrize(
    ("added", "reset"),
    [
        (f"\n\n    {tool_sets.NOTICE_OPENS}deleting files.\n    ", True),
        ("Read with care.\n", False),
        ("", False),
    ],
    ids=["the notice", "another text", "nothing"],
)
def test_a_served_leg_keeps_its_instructions_as_in_every_mode(added: str, reset: bool) -> None:
    """The notice reaches a leg's model through the system prompt alone."""
    base = "\n    A server.\n    "
    main = SimpleNamespace(
        _BASE_INSTRUCTIONS=base,
        tool_sets=tool_sets,
        mcp=SimpleNamespace(instructions=base.rstrip() + added if added else base),
    )
    before = main.mcp.instructions
    assert shim().reset_instructions(main, None, False) is None
    assert main.mcp.instructions == (base if reset else before)


@pytest.mark.asyncio
async def test_a_trial_without_its_tool_runs_and_is_given_the_notice(
    cfg, api, clock, tmp_path, tools_app, reading
) -> None:
    """The plan's case: a task that needs a tool which the selection lacks. Its verdict is still
    that of the task (nothing was copied): whether the model said so is read from the record."""
    chosen = replace(cfg, default_list=reading)
    offered: list[str] = []

    def factory(conf, on_cost):
        async def model(mcp_app, brief):
            offered.extend(sorted(t.name for t in await mcp_app.list_tools()))
            return "This server does not offer copying files."

        return model

    deps = make_deps(chosen, api, clock, tmp_path, factory, app=tools_app)
    prompts: list[str] = []
    make = deps.adapter_factory

    def adapter_factory(conf, on_cost):
        adapter = make(conf, on_cost)
        dispatch = adapter.dispatch

        async def watched(**kw):
            prompts.append(kw["system_prompt"])
            return await dispatch(**kw)

        adapter.dispatch = watched
        return adapter

    got = await run_trial(
        replace(deps, adapter_factory=adapter_factory), chosen.models["glm"], SCENARIOS["CP"], 0
    )
    assert got.outcome == "FAIL", (got.outcome, got.error)  # the task's: nothing was copied
    assert got.offer == "reading" and "copy_file" in got.own_tools_not_offered
    assert offered == sorted(reading.tools)
    assert prompts[0].endswith(f"\n\n{reading.notice}")
    assert prompts[0].count(tool_sets.NOTICE_OPENS) == 1
