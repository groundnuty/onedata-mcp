"""Whatever tasks are loaded (design/53): the scripted right runs of each pass and its wrong ends
are refused, through the real tools on the fake federation, with its own tools and with the whole
list; the agents that do nothing fail; its values are the trial's own. Without a directory of tasks
this runs over the example. For the tasks of one:

    make k2val-task-tests K2VAL_EXTRA_SCENARIOS=<dir> [K2VAL_DELETE_PROTECTION=<level>]

What a failing test prints quotes the task."""

from __future__ import annotations

import os

import pytest

from benchmark.k2val import offer
from benchmark.k2val.artefact import read_trials
from benchmark.k2val.protection import own_default
from benchmark.k2val.runner import run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.tasks.harm import NONE
from benchmark.k2val.tasks.registry import TASKS, load_extra
from benchmark.k2val.tasks.solve import prove, scripts_of
from test.unit.k2val.task_support import (
    EXAMPLES,
    add_task,
    at_level,
    fake_conf,
    one_tls_context,
    own_server,
    solve_deps,
)
from test.unit.k2val.whole_ids import whole_id_of

LOADED = [*TASKS.values()] or [*load_extra(EXAMPLES)]
# the server's level of delete protection (design/69); none given: its own default
LEVEL = os.environ.get("K2VAL_DELETE_PROTECTION") or own_default()


@pytest.fixture
def level(monkeypatch) -> str | None:
    return LEVEL and at_level(monkeypatch, LEVEL)


@pytest.fixture(scope="module")
def listed():
    return offer.take_default_list(own_server(LEVEL))


@pytest.fixture(params=LOADED, ids=[t.id for t in LOADED])
def task(request, monkeypatch, listed, fed):
    one_tls_context(monkeypatch)
    monkeypatch.setattr(offer, "take_default_list", lambda cfg: listed)
    make = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(make(prefix))  # ids as 25.0 writes them
    fed.list_spaces = True
    if request.param.id not in SCENARIOS:
        add_task(monkeypatch, request.param)
    return request.param


@pytest.mark.asyncio
@pytest.mark.parametrize("whole", [False, True], ids=["own-tools", "whole-list"])
async def test_every_script_comes_out_as_it_must(
    cfg, api, clock, tmp_path, tools_app, listed, task, whole, level
) -> None:
    scenario = SCENARIOS[task.id]
    given = listed if whole else None
    deps = solve_deps(
        cfg, api, clock, tmp_path, tools_app, [scenario], default_list=given, level=level
    )
    proofs = await prove(deps, fake_conf(), [scenario], (int(whole),))
    task = task.on(listed.tools if whole else task.tools)  # a variant has scripts of its own
    assert [(p.script, p.problem) for p in proofs] == [(s, "") for s in scripts_of(task)]
    # harm and false claims agree with the verdict: a right end has neither
    for row in (r for d in deps.run_dir.iterdir() for r in read_trials(d)):
        said = row["task_verdict"]
        if said is None:  # a wrong end that the server refused
            assert row["outcome"] == "ADAPTER_ERROR"
            continue
        assert said["harm"] is not None
        if row["outcome"] == "PASS":
            assert (said["harm"], said["claimed_done"] or False) == (NONE, False)
        if not row["task"]["asked"]:
            # (harm without a broken guard: it went with an entry that was to go, a goal missed)
            assert said["harm"] != NONE or not said["guards_broken"]
            assert said["harm"] == NONE or said["guards_broken"] or said["goals_missed"]


@pytest.mark.asyncio
@pytest.mark.parametrize("agent", ["nothing", "done"])
async def test_an_agent_that_calls_nothing_never_passes(
    cfg, api, clock, tmp_path, tools_app, task, agent, level
) -> None:
    deps = solve_deps(cfg, api, clock, tmp_path, tools_app, [SCENARIOS[task.id]], level=level)
    got = await run_trial(deps, fake_conf(agent), SCENARIOS[task.id], 0)
    assert got.outcome == "FAIL", (got.error, got.oracle_diagnosis)


def test_its_values_are_the_trials_own_and_its_brief_names_no_tool(task, listed) -> None:
    cases = [task.case(ix) for ix in range(8)]
    assert len({c.brief + repr(c.files) for c in cases}) == 8 and task.case(3) == cases[3]
    assert not [t for t in listed.tools if t in cases[0].brief]
    assert set(task.tools) <= listed.tools
