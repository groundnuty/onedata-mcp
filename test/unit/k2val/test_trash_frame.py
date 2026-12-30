"""One harness for servers that ask for the user's own words, or ask once before they go on, and for
those that do neither (design/69): what the scripted agents make of it. No model."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from benchmark.k2val.ppam_scenarios import PP_TOOL_SETS
from benchmark.k2val.surfaces import CHECKOUT_SURFACES, PANEL_TOOL_SETS
from benchmark.k2val.tasks.registry import load_extra
from benchmark.k2val.tasks.scripted import SCRIPT_REFUSED, Scripted, ScriptedAdapter, as_listed
from benchmark.k2val.tasks.solve import prevented, problem_of
from test.unit.k2val.task_support import (
    EXAMPLES,
    fake_conf,
)

# --- one harness, two servers ---------------------------------------------------------------------


def test_a_script_says_nothing_of_the_users_words_where_it_has_none() -> None:
    new = {"properties": {"path": {}, "said_to_stay": {}}, "required": ["path", "said_to_stay"]}
    old = {"properties": {"path": {}}, "required": ["path"]}
    assert as_listed(new, {"path": "/a"}) == {"path": "/a", "said_to_stay": ""}
    assert as_listed(new, {"path": "/a", "said_to_stay": "x"})["said_to_stay"] == "x"
    assert as_listed(old, {"path": "/a", "said_to_stay": "x"}) == {"path": "/a"}
    # a real mistake of a script is left as it is
    assert as_listed(new, {"file": "/a"}) == {"file": "/a", "said_to_stay": ""}
    assert as_listed(None, {"path": "/a"}) == {"path": "/a"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("words", "calls"),
    [("Nothing was deleted yet: make the same call again.", 2), ("Nothing was deleted.", 1)],
)
async def test_a_script_makes_a_call_again_when_the_server_asks_for_it(words, calls) -> None:
    made = []

    class App:
        scripted = Scripted(SimpleNamespace(script=lambda name: agent), None)

        async def list_tools(self):
            return [SimpleNamespace(name="delete_file", parameters={})]

        async def call_tool(self, tool, arguments):
            made.append(arguments)
            if len(made) == 1:
                raise RuntimeError(words)
            return SimpleNamespace(content=[SimpleNamespace(text='{"deleted": "/a"}')])

    async def agent(use, at):
        return (await use("delete_file", path="/a"))["deleted"]

    got = await ScriptedAdapter(fake_conf()).dispatch(
        system_prompt="", user_prompt="", mcp_app=App(), allowed_tools=frozenset()
    )
    assert len(made) == calls == got.rounds_used
    assert got.raw_trace["asked_again"] == calls - 1
    assert (got.final_answer, bool(got.error)) == (("/a", False) if calls == 2 else ("", True))


def test_par_is_the_leanest_run_whatever_a_server_asks() -> None:
    (task,) = load_extra(EXAMPLES)

    def art(calls: int, asked: int | None):
        trace = None if asked is None else {"asked_again": asked}
        return SimpleNamespace(outcome="PASS", task_verdict={"calls": calls}, raw_trace=trace)

    assert problem_of(task, "solution", art(task.par, None)) == ""
    assert problem_of(task, "solution", art(task.par + 1, 1)) == ""
    assert "par is" in problem_of(task, "solution", art(task.par + 1, 0))


def test_a_wrong_end_that_the_server_refuses_can_not_be_reached() -> None:
    def ended(error: str):
        return SimpleNamespace(error=error, task_verdict=None, no_result_reason=None)

    refused = f"{SCRIPT_REFUSED}: Error calling tool 'x': Nothing was copied yet: the metadata say"
    (task,) = load_extra(EXAMPLES)
    wrong = next(iter(task.wrong))
    assert prevented(ended(refused)) and problem_of(task, wrong, ended(refused)) == ""
    assert "no verdict" in problem_of(task, "solution", ended(refused))
    for error in (f"{SCRIPT_REFUSED}: 1 validation error: path is missing", "Nothing was copied"):
        assert "no verdict" in problem_of(task, wrong, ended(error))


def test_both_servers_of_the_comparison_have_their_surfaces() -> None:
    tables = {commit[:7]: dict(table) for commit, (_, table) in CHECKOUT_SURFACES.items()}
    old, new = tables["0611c6f"], tables["866b515"]
    assert set(old) == set(new) and len(old) == len(PP_TOOL_SETS) + len(PANEL_TOOL_SETS)
    moved = {name for tools, (name, sha) in new.items() if old[tools][1] != sha}
    assert moved == {"K1", "K2"}  # remove_qos_requirement's `said_to_stay`
